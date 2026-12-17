#!python
"""Tests for the PythonOrgDownloads robustness
Listing and downloading against a fake "requests.get", so no network is involved: unexpected file names, HTTP errors, timeouts, and interrupted transfers.
"""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from requests import ConnectionError as RequestsConnectionError, HTTPError

import python_org_downloads
from python_org_downloads import InvalidVersionStringError, NormalizedPythonVersion, PythonOrgArtifact, PythonOrgDownloads, UnknownArtifactFormatError


class FakeResponse:
	"""Fake requests.Response
	Just enough of the interface for the code under test: text, raise_for_status, iter_content, and the context manager protocol.
	"""

	def __init__(self, text='', status_code=200, chunks=(), fail_after_chunks=None):
		"""Magic initialization
		Stores the canned response.

		:param text: the body, for pages
		:type text: str
		:param status_code: the HTTP status code; 400 and above make raise_for_status raise HTTPError
		:type status_code: int
		:param chunks: the body, for streamed downloads
		:type chunks: tuple[bytes]
		:param fail_after_chunks: if set, the stream breaks (ConnectionError) after yielding this many chunks
		:type fail_after_chunks: int|None
		"""

		self.text = text
		self.status_code = status_code
		self.chunks = chunks
		self.fail_after_chunks = fail_after_chunks

	def __enter__(self):
		"""Context manager entry"""

		return self

	def __exit__(self, exc_type, exc_value, traceback):
		"""Context manager exit, doesn't swallow exceptions"""

		return False

	def raise_for_status(self):
		"""Raise HTTPError for error status codes, like the real thing"""

		if self.status_code >= 400:
			raise HTTPError(f'{self.status_code} Error')

	def iter_content(self, chunk_size=1):
		"""Yield the canned chunks, breaking the stream if requested

		:param chunk_size: ignored
		:type chunk_size: int
		:return: the chunks
		:rtype: Iterator[bytes]
		"""

		for index, chunk in enumerate(self.chunks):
			if index == self.fail_after_chunks:
				raise RequestsConnectionError('Connection broken')
			yield chunk


class ListingTest(TestCase):
	"""Tests for listing directories
	A directory listing with a mix of known artifacts, related files, and names that look like artifacts but can't be parsed.
	"""

	DIRECTORY_LISTING = '''<html><body><pre>
		<a href="../">../</a>
		<a href="Python-3.14.5.tar.xz">Python-3.14.5.tar.xz</a>
		<a href="Python-3.14.5.tar.xz.sigstore">Python-3.14.5.tar.xz.sigstore</a>
		<a href="python-3.14.5-amd64.exe">python-3.14.5-amd64.exe</a>
		<a href="python-3.14.5-brand-new-platform.zip">python-3.14.5-brand-new-platform.zip</a>
		<a href="python-3.14.5x1.exe">python-3.14.5x1.exe</a>
		<a href="python3145.chm">python3145.chm</a>
	</pre></body></html>'''

	ROOT_LISTING = '''<html><body><pre>
		<a href="../">../</a>
		<a href="3.14.5/">3.14.5/</a>
		<a href="3.9.0/">3.9.0/</a>
		<a href="doc/">doc/</a>
	</pre></body></html>'''

	def test_unknown_format_skipped_with_warning(self):
		"""Test a file with an unknown format is skipped with a warning naming it, while the rest of the directory is listed"""

		with patch.object(python_org_downloads, 'requests_get', return_value=FakeResponse(self.DIRECTORY_LISTING)), self.assertLogs(python_org_downloads.LOGGER, level='WARNING') as logs:
			artifacts = PythonOrgDownloads._list_release_artifacts_in_directory('3.14.5/')
		self.assertEqual([str(artifact) for artifact in artifacts], ['3.14.5/Python-3.14.5.tar.xz', '3.14.5/python-3.14.5-amd64.exe'])
		self.assertEqual(len(logs.output), 1)
		self.assertIn('3.14.5/python-3.14.5-brand-new-platform.zip', logs.output[0])

	def test_related_files_still_detected(self):
		"""Test skipping unknown files doesn't affect the related files detection"""

		with patch.object(python_org_downloads, 'requests_get', return_value=FakeResponse(self.DIRECTORY_LISTING)), self.assertLogs(python_org_downloads.LOGGER, level='WARNING'):
			artifacts = PythonOrgDownloads._list_release_artifacts_in_directory('3.14.5/')
		self.assertEqual(artifacts[0].related, ['.sigstore'])

	def test_listing_requests_use_timeout(self):
		"""Test the page requests carry the class timeout"""

		with patch.object(python_org_downloads, 'requests_get', return_value=FakeResponse(self.ROOT_LISTING)) as fake_get:
			versions = PythonOrgDownloads._list_release_directory_versions()
		self.assertEqual(versions, [(3, 9, 0), (3, 14, 5)])
		self.assertEqual(fake_get.call_args.kwargs['timeout'], PythonOrgDownloads.REQUEST_TIMEOUT)

	def test_root_listing_http_error(self):
		"""Test an HTTP error on the root listing is raised instead of parsing the error page"""

		with patch.object(python_org_downloads, 'requests_get', return_value=FakeResponse('<a href="3.14.5/">3.14.5/</a>', status_code=503)):
			self.assertRaises(HTTPError, PythonOrgDownloads._list_release_directory_versions)

	def test_directory_listing_http_error(self):
		"""Test an HTTP error on a directory listing is raised instead of parsing the error page"""

		with patch.object(python_org_downloads, 'requests_get', return_value=FakeResponse(self.DIRECTORY_LISTING, status_code=404)):
			self.assertRaises(HTTPError, PythonOrgDownloads._list_release_artifacts_in_directory, '3.14.5/')


class UnparseableNamesTest(TestCase):
	"""Tests for the exceptions raised on names that can't be parsed"""

	def test_unknown_format(self):
		"""Test an unknown format raises UnknownArtifactFormatError (still a ValueError, for existing callers)"""

		self.assertRaises(UnknownArtifactFormatError, PythonOrgArtifact, 'python-3.14.5-brand-new-platform.zip')
		self.assertTrue(issubclass(UnknownArtifactFormatError, ValueError))

	def test_unknown_release_level(self):
		"""Test a release level outside RELEASELEVEL_MAP raises InvalidVersionStringError, instead of KeyError"""

		self.assertRaises(InvalidVersionStringError, NormalizedPythonVersion.from_distribution_file, 'python-3.14.5x1.exe')


class DownloadTest(TestCase):
	"""Tests for downloading artifacts
	Downloads go to a temporary directory.
	"""

	def setUp(self):
		"""Fixture setup
		A temporary destination directory and the artifact to download.
		"""

		temporary_directory = TemporaryDirectory()
		self.addCleanup(temporary_directory.cleanup)
		self.destination_dir = Path(temporary_directory.name)
		self.artifact = PythonOrgArtifact('python-3.14.5-amd64.exe', parent_path='3.14.5')
		self.local_file = self.destination_dir / 'python-3.14.5-amd64.exe'
		self.partial_file = self.destination_dir / 'python-3.14.5-amd64.exe.part'

	def download(self, response, overwrite=False):
		"""Run a download against a fake response

		:param response: what the fake "requests.get" returns
		:type response: FakeResponse
		:param overwrite: passed as is to download_artifact
		:type overwrite: bool
		:return: the result of download_artifact and the fake "requests.get"
		:rtype: tuple[Path, unittest.mock.MagicMock]
		"""

		with patch.object(python_org_downloads, 'requests_get', return_value=response) as fake_get:
			return PythonOrgDownloads.download_artifact(self.artifact, destination_dir=self.destination_dir, overwrite=overwrite), fake_get

	def test_successful_download(self):
		"""Test a complete transfer ends up in the final file, with no partial file left"""

		result, fake_get = self.download(FakeResponse(chunks=(b'abc', b'def')))
		self.assertEqual(result, self.local_file)
		self.assertEqual(self.local_file.read_bytes(), b'abcdef')
		self.assertFalse(self.partial_file.exists())
		self.assertEqual(fake_get.call_args.args, ('https://www.python.org/ftp/python/3.14.5/python-3.14.5-amd64.exe',))
		self.assertEqual(fake_get.call_args.kwargs, {'stream': True, 'timeout': PythonOrgDownloads.REQUEST_TIMEOUT})

	def test_http_error(self):
		"""Test an HTTP error is raised and leaves no file behind"""

		self.assertRaises(HTTPError, self.download, FakeResponse(chunks=(b'Not Found',), status_code=404))
		self.assertFalse(self.local_file.exists())
		self.assertFalse(self.partial_file.exists())

	def test_interrupted_download(self):
		"""Test an interrupted transfer is raised and leaves no truncated file behind"""

		self.assertRaises(RequestsConnectionError, self.download, FakeResponse(chunks=(b'abc', b'def'), fail_after_chunks=1))
		self.assertFalse(self.local_file.exists())
		self.assertFalse(self.partial_file.exists())

	def test_interrupted_download_keeps_existing_file(self):
		"""Test an interrupted transfer with overwrite doesn't destroy the file that was already there"""

		self.local_file.write_bytes(b'previous')
		self.assertRaises(RequestsConnectionError, self.download, FakeResponse(chunks=(b'abc', b'def'), fail_after_chunks=1), overwrite=True)
		self.assertEqual(self.local_file.read_bytes(), b'previous')
		self.assertFalse(self.partial_file.exists())

	def test_overwrite_replaces_existing_file(self):
		"""Test a complete transfer with overwrite replaces the existing file"""

		self.local_file.write_bytes(b'previous')
		self.download(FakeResponse(chunks=(b'abc',)), overwrite=True)
		self.assertEqual(self.local_file.read_bytes(), b'abc')

	def test_existing_file_not_downloaded(self):
		"""Test an existing file is returned without a request when not overwriting"""

		self.local_file.write_bytes(b'previous')
		result, fake_get = self.download(FakeResponse(chunks=(b'abc',)))
		self.assertEqual(result, self.local_file)
		self.assertEqual(self.local_file.read_bytes(), b'previous')
		fake_get.assert_not_called()
