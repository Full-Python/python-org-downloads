#!python
"""Tests for selecting releases and artifacts
The PythonOrgDownloads listing, selection, and report methods against a small fake python.org (real file names), so no network is involved.
"""

from contextlib import redirect_stdout
from io import StringIO
from os import environ
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from .fakes import FakeSite
import python_org_downloads
from python_org_downloads import PythonOrgDownloads


class FakeSiteTestCase(TestCase):
	"""Base for tests against the fake site
	A legacy "src" directory, a few release directories (one with pre-releases and a final, one with pre-releases only) and a non-release directory.
	"""

	DIRECTORIES = {
		'src': [
			'python-1.5.2b1.tar.gz',
			'python-1.5.2.tar.gz',
			'Python-1.6.tar.gz',
			'python-1.6.tar.gz',
			'python-2.0b1.tar.gz',
			'python-2.0.tar.gz',
		],
		'doc': [
			'3.14.0/',
		],
		'2.0.1': [
			'Python-2.0.1.exe',
			'Python-2.0.1.tgz',
		],
		'3.13.9': [
			'Python-3.13.9.tar.xz',
			'Python-3.13.9.tar.xz.sigstore',
			'Python-3.13.9.tgz',
			'python-3.13.9-amd64-webinstall.exe',
			'python-3.13.9-amd64.exe',
			'python-3.13.9.exe',
		],
		'3.14.0': [
			'Python-3.14.0rc2.tar.xz',
			'Python-3.14.0rc3.tar.xz',
			'Python-3.14.0.tar.xz',
			'python-3.14.0-amd64.exe',
		],
		'3.15.0': [
			'Python-3.15.0a1.tar.xz',
			'Python-3.15.0b1.tar.xz',
			'python-3.15.0b1-amd64.exe',
		],
	}

	FILES = {
		'3.13.9/Python-3.13.9.tar.xz': b'3.13.9 source',
		'3.15.0/Python-3.15.0b1.tar.xz': b'3.15.0b1 source',
	}

	def setUp(self):
		"""Fixture setup
		Replaces "requests.get" with the fake site.
		"""

		self.site = FakeSite(self.DIRECTORIES, self.FILES)
		site_patcher = patch.object(python_org_downloads, 'requests_get', self.site)
		site_patcher.start()
		self.addCleanup(site_patcher.stop)

	@staticmethod
	def paths(artifacts):
		"""The paths of the artifacts, as strings

		:param artifacts: the artifacts
		:type artifacts: list[PythonOrgArtifact]
		:return: their paths
		:rtype: list[str]
		"""

		return [str(artifact) for artifact in artifacts]


class ListVersionArtifactsTest(FakeSiteTestCase):
	"""Tests for PythonOrgDownloads.list_version_artifacts"""

	def test_release_directory(self):
		"""Test the artifacts of a version come from its directory, sorted"""

		self.assertEqual(self.paths(PythonOrgDownloads.list_version_artifacts(3, 13, 9)), ['3.13.9/Python-3.13.9.tar.xz', '3.13.9/Python-3.13.9.tgz', '3.13.9/python-3.13.9-amd64-webinstall.exe', '3.13.9/python-3.13.9-amd64.exe', '3.13.9/python-3.13.9.exe'])

	def test_final_only(self):
		"""Test final_only (the default) leaves the pre-releases out"""

		self.assertEqual(self.paths(PythonOrgDownloads.list_version_artifacts(3, 14, 0)), ['3.14.0/Python-3.14.0.tar.xz', '3.14.0/python-3.14.0-amd64.exe'])
		self.assertEqual(self.paths(PythonOrgDownloads.list_version_artifacts(3, 14, 0, final_only=False)), ['3.14.0/Python-3.14.0.tar.xz', '3.14.0/Python-3.14.0rc2.tar.xz', '3.14.0/Python-3.14.0rc3.tar.xz', '3.14.0/python-3.14.0-amd64.exe'])

	def test_numbers_as_strings(self):
		"""Test the version numbers can be strings, like from the command line"""

		self.assertEqual(PythonOrgDownloads.list_version_artifacts('3', '14', '0'), PythonOrgDownloads.list_version_artifacts(3, 14, 0))

	def test_missing_version(self):
		"""Test a version without directory raises ValueError"""

		self.assertRaises(ValueError, PythonOrgDownloads.list_version_artifacts, 3, 16, 0)

	def test_legacy_version(self):
		"""Test versions up to LEGACY_THRESHOLD come from the legacy directory, filtered by version, without reading the release directories"""

		self.assertEqual(self.paths(PythonOrgDownloads.list_version_artifacts(1, 6)), ['src/Python-1.6.tar.gz', 'src/python-1.6.tar.gz'])
		self.assertEqual(self.site.requested, ['src'])

	def test_legacy_threshold_is_inclusive(self):
		"""Test the threshold version itself (2.0.0) is a legacy one, and final_only applies there too"""

		self.assertEqual(self.paths(PythonOrgDownloads.list_version_artifacts(2, 0, 0)), ['src/python-2.0.tar.gz'])
		self.assertEqual(self.paths(PythonOrgDownloads.list_version_artifacts(2, 0, 0, final_only=False)), ['src/python-2.0.tar.gz', 'src/python-2.0b1.tar.gz'])


class ListReleaseVersionsTest(FakeSiteTestCase):
	"""Tests for PythonOrgDownloads.list_release_versions"""

	def test_final_only(self):
		"""Test final versions as 3-item tuples, with the newest directories holding only pre-releases left out"""

		versions = PythonOrgDownloads.list_release_versions()
		self.assertEqual(versions, [(1, 5, 2), (1, 6, 0), (2, 0, 0), (2, 0, 1), (3, 13, 9), (3, 14, 0)])
		self.assertTrue(all(len(version) == 3 for version in versions))

	def test_every_version(self):
		"""Test every version of every artifact, pre-releases included, as 5-item tuples"""

		versions = PythonOrgDownloads.list_release_versions(final_only=False)
		self.assertEqual(versions, [(1, 5, 2, 'beta', 1), (1, 5, 2, 'final', 0), (1, 6, 0, 'final', 0), (2, 0, 0, 'beta', 1), (2, 0, 0, 'final', 0), (2, 0, 1, 'final', 0), (3, 13, 9, 'final', 0), (3, 14, 0, 'candidate', 2), (3, 14, 0, 'candidate', 3), (3, 14, 0, 'final', 0), (3, 15, 0, 'alpha', 1), (3, 15, 0, 'beta', 1)])


class LatestVersionTest(FakeSiteTestCase):
	"""Tests for PythonOrgDownloads.latest_version"""

	def test_final_only(self):
		"""Test the latest version with a final release, skipping newer directories with pre-releases only"""

		self.assertEqual(PythonOrgDownloads.latest_version(), (3, 14, 0))

	def test_any_release_level(self):
		"""Test the latest version including pre-releases"""

		self.assertEqual(PythonOrgDownloads.latest_version(final_only=False), (3, 15, 0, 'beta', 1))

	def test_download_final(self):
		"""Test downloading the source tarball of the latest final version"""

		with patch.object(PythonOrgDownloads, 'download_artifact', return_value=Path('downloaded')) as fake_download:
			version, local_file = PythonOrgDownloads.latest_version(download_tarball=True)
		self.assertEqual(version, (3, 14, 0))
		self.assertEqual(local_file, Path('downloaded'))
		self.assertEqual(str(fake_download.call_args.args[0]), '3.14.0/Python-3.14.0.tar.xz')

	def test_download_pre_release(self):
		"""Test downloading the source tarball of the latest version when it's a pre-release (its release level and serial must be honored)"""

		with patch.object(PythonOrgDownloads, 'download_artifact', return_value=Path('downloaded')) as fake_download:
			version, local_file = PythonOrgDownloads.latest_version(final_only=False, download_tarball=True)
		self.assertEqual(version, (3, 15, 0, 'beta', 1))
		self.assertEqual(str(fake_download.call_args.args[0]), '3.15.0/Python-3.15.0b1.tar.xz')


class DownloadReleaseTest(FakeSiteTestCase):
	"""Tests for PythonOrgDownloads.download_release
	The artifact is picked by version, release level, serial, type, and exact format.
	"""

	def selected(self, *args, **kwargs):
		"""Run download_release with download_artifact replaced, returning the path of the selected artifact

		:param args: passed as is to download_release
		:type args: tuple
		:param kwargs: passed as is to download_release
		:type kwargs: dict
		:return: the path of the artifact that would be downloaded
		:rtype: str
		"""

		with patch.object(PythonOrgDownloads, 'download_artifact', return_value=Path('downloaded')) as fake_download:
			PythonOrgDownloads.download_release(*args, **kwargs)
		return str(fake_download.call_args.args[0])

	def test_default_is_xz_source(self):
		"""Test the default artifact is the final xz source tarball"""

		self.assertEqual(self.selected(3, 13, 9), '3.13.9/Python-3.13.9.tar.xz')

	def test_other_format(self):
		"""Test another format of the same type"""

		self.assertEqual(self.selected(3, 13, 9, artifact_format={'format': 'tarball_deflate'}), '3.13.9/Python-3.13.9.tgz')

	def test_windows_installers(self):
		"""Test the format tells apart the installers: the architecture (with its default) and the webinstall flag"""

		self.assertEqual(self.selected(3, 13, 9, artifact_type='windows-release', artifact_format={'arch': 'amd64', 'format': 'executable'}), '3.13.9/python-3.13.9-amd64.exe')
		self.assertEqual(self.selected(3, 13, 9, artifact_type='windows-release', artifact_format={'arch': 'amd64', 'format': 'executable', 'webinstall': True}), '3.13.9/python-3.13.9-amd64-webinstall.exe')
		self.assertEqual(self.selected(3, 13, 9, artifact_type='windows-release', artifact_format={'arch': 'win32', 'format': 'executable'}), '3.13.9/python-3.13.9.exe')

	def test_pre_release(self):
		"""Test the release level and serial pick among the pre-releases"""

		self.assertEqual(self.selected(3, 14, 0, releaselevel='candidate', serial=3), '3.14.0/Python-3.14.0rc3.tar.xz')

	def test_no_match(self):
		"""Test a missing serial, type, or a partial format raises ValueError (formats must match exactly)"""

		self.assertRaises(ValueError, self.selected, 3, 14, 0, releaselevel='candidate', serial=9)
		self.assertRaises(ValueError, self.selected, 3, 13, 9, artifact_type='macos-release')
		self.assertRaises(ValueError, self.selected, 3, 13, 9, artifact_type='windows-release', artifact_format={'format': 'executable'})

	def test_download_options_passed_through(self):
		"""Test the download options reach download_artifact"""

		with patch.object(PythonOrgDownloads, 'download_artifact', return_value=Path('downloaded')) as fake_download:
			PythonOrgDownloads.download_release(3, 13, 9, stream_chunk_size=1024, destination_dir='somewhere', overwrite=True)
		self.assertEqual(fake_download.call_args.kwargs, {'stream_chunk_size': 1024, 'destination_dir': 'somewhere', 'overwrite': True})

	def test_end_to_end(self):
		"""Test the selected artifact is actually downloaded"""

		with TemporaryDirectory() as destination_dir:
			local_file = PythonOrgDownloads.download_release(3, 13, 9, destination_dir=destination_dir)
			self.assertEqual(local_file, Path(destination_dir) / 'Python-3.13.9.tar.xz')
			self.assertEqual(local_file.read_bytes(), b'3.13.9 source')


class ListAllReleaseArtifactsTest(FakeSiteTestCase):
	"""Tests for PythonOrgDownloads.list_all_release_artifacts"""

	def test_final_only(self):
		"""Test every final artifact on the site, legacy ones included, sorted (non-release directories are ignored)"""

		self.assertEqual(self.paths(PythonOrgDownloads.list_all_release_artifacts(final_only=True)), ['2.0.1/Python-2.0.1.exe', '2.0.1/Python-2.0.1.tgz', '3.13.9/Python-3.13.9.tar.xz', '3.13.9/Python-3.13.9.tgz', '3.13.9/python-3.13.9-amd64-webinstall.exe', '3.13.9/python-3.13.9-amd64.exe', '3.13.9/python-3.13.9.exe', '3.14.0/Python-3.14.0.tar.xz', '3.14.0/python-3.14.0-amd64.exe', 'src/Python-1.6.tar.gz', 'src/python-1.5.2.tar.gz', 'src/python-1.6.tar.gz', 'src/python-2.0.tar.gz'])
		self.assertNotIn('doc', self.site.requested)

	def test_everything(self):
		"""Test every artifact on the site (the default), pre-releases included"""

		artifacts = PythonOrgDownloads.list_all_release_artifacts()
		self.assertEqual(len(artifacts), sum(len([name for name in names if not name.endswith(('/', '.sigstore'))]) for directory, names in self.DIRECTORIES.items() if directory != 'doc'))
		self.assertEqual(artifacts, sorted(artifacts))
		self.assertIn('3.15.0/Python-3.15.0a1.tar.xz', self.paths(artifacts))


class ReportsTest(FakeSiteTestCase):
	"""Tests for the command line reports
	The tables are printed by rich to stdout, which is captured; the terminal is made wide enough for the rows to fit unwrapped.
	"""

	def report(self, method, *args, **kwargs):
		"""Run a report capturing what it prints

		:param method: the report method
		:type method: Callable
		:param args: passed as is to the method
		:type args: tuple
		:param kwargs: passed as is to the method
		:type kwargs: dict
		:return: the returned value and the printed output
		:rtype: tuple[str, str]
		"""

		output = StringIO()
		with patch.dict(environ, {'COLUMNS': '300'}), redirect_stdout(output):
			result = method(*args, **kwargs)
		return result, output.getvalue()

	def test_version_report(self):
		"""Test the version report has a row per artifact of the version (pre-releases included), with its version, type, format, and path"""

		result, output = self.report(PythonOrgDownloads.report_version_artifacts, 3, 14, 0)
		self.assertEqual(result, '')
		for header in ('Version', 'Type', 'Format', 'Path'):
			self.assertIn(header, output)
		for artifact in PythonOrgDownloads.list_version_artifacts(3, 14, 0, final_only=False):
			with self.subTest(artifact=str(artifact)):
				row = next(line for line in output.splitlines() if str(artifact) in line)
				self.assertIn(str(artifact.release_version), row)
				self.assertIn(artifact.release_type, row)
				self.assertIn(str(artifact.release_format), row)

	def test_all_report(self):
		"""Test the whole site report has a row per artifact, honoring final_only"""

		result, output = self.report(PythonOrgDownloads.report_all_release_artifacts, final_only=True)
		self.assertEqual(result, '')
		for artifact in PythonOrgDownloads.list_all_release_artifacts(final_only=True):
			with self.subTest(artifact=str(artifact)):
				self.assertIn(str(artifact), output)
		self.assertNotIn('rc2', output)


class EmptyNewestDirectoryTest(FakeSiteTestCase):
	"""Tests for a site whose newest release directory has no artifacts yet (like one created ahead of its first upload)"""

	DIRECTORIES = {
		'src': [],
		'3.13.9': ['Python-3.13.9.tar.xz'],
		'3.14.0': ['Python-3.14.0rc1.tar.xz'],
		'3.15.0': [],
	}

	FILES = {}

	def test_latest_version(self):
		"""Test the empty directory is skipped looking for the latest version"""

		self.assertEqual(PythonOrgDownloads.latest_version(final_only=False), (3, 14, 0, 'candidate', 1))
		self.assertEqual(PythonOrgDownloads.latest_version(), (3, 13, 9))

	def test_list_release_versions(self):
		"""Test the empty directory is left out of the final versions"""

		self.assertEqual(PythonOrgDownloads.list_release_versions(), [(3, 13, 9)])


class NoFinalReleaseTest(FakeSiteTestCase):
	"""Tests for a site without any final release"""

	DIRECTORIES = {
		'src': [],
		'3.14.0': ['Python-3.14.0rc1.tar.xz'],
	}

	FILES = {}

	def test_latest_version(self):
		"""Test looking for the latest final version raises ValueError (also when downloading), while pre-releases are still found"""

		self.assertRaises(ValueError, PythonOrgDownloads.latest_version)
		self.assertRaises(ValueError, PythonOrgDownloads.latest_version, download_tarball=True)
		self.assertEqual(PythonOrgDownloads.latest_version(final_only=False), (3, 14, 0, 'candidate', 1))

	def test_list_release_versions(self):
		"""Test no final versions are reported (the directories with pre-releases only are left out)"""

		self.assertEqual(PythonOrgDownloads.list_release_versions(), [])


class EmptySiteTest(FakeSiteTestCase):
	"""Tests for a site without any release"""

	DIRECTORIES = {
		'src': [],
	}

	FILES = {}

	def test_latest_version(self):
		"""Test looking for the latest version raises ValueError"""

		self.assertRaises(ValueError, PythonOrgDownloads.latest_version, final_only=False)
