#!python
"""Test doubles for the network
A fake "requests.get" response and a fake python.org downloads site, to test listing and downloading without the network.
"""

from requests import ConnectionError as RequestsConnectionError, HTTPError

from python_org_downloads import PythonOrgDownloads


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


def listing_page(*names):
	"""Build a directory listing page
	Mimics the python.org autoindex: a parent link followed by a link per entry.

	:param names: the entries, directories ending with "/"
	:type names: str
	:return: the HTML page
	:rtype: str
	"""

	links = ''.join(f'<a href="{name}">{name}</a>\n' for name in names)
	return f'<html><body><pre><a href="../">../</a>\n{links}</pre></body></html>'


class FakeSite:
	"""Fake python.org downloads site
	A replacement for "requests.get" serving directory listings and files by their path under PythonOrgDownloads.BASE_URL; anything else is a 404. Every requested path is recorded in "requested".
	"""

	def __init__(self, directories, files=None):
		"""Magic initialization
		Stores the site content. The root listing is derived from the directory names.

		:param directories: the entries of each directory, by directory path (like "3.14.5" or "src")
		:type directories: dict[str, list[str]]
		:param files: the content of downloadable files, by path (like "3.14.5/Python-3.14.5.tar.xz")
		:type files: dict[str, bytes]|None
		"""

		self.directories = directories
		self.files = {} if files is None else files
		self.requested = []

	def __call__(self, url, **kwargs):
		"""Serve a request
		Same signature as "requests.get"; trailing slashes are not significant.

		:param url: the requested URL
		:type url: str
		:param kwargs: ignored ("stream", "timeout", etc.)
		:type kwargs: dict
		:return: the response
		:rtype: FakeResponse
		"""

		path = url.removeprefix(PythonOrgDownloads.BASE_URL).strip('/')
		self.requested.append(path)
		if not path:
			return FakeResponse(listing_page(*(f'{directory}/' for directory in self.directories)))
		if path in self.directories:
			return FakeResponse(listing_page(*self.directories[path]))
		if path in self.files:
			return FakeResponse(chunks=(self.files[path],))
		return FakeResponse('<html><body>Not Found</body></html>', status_code=404)
