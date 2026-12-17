#!python
"""Tests for PythonOrgArtifact
What callers get for an artifact name (real python.org names): its type and its final format, after the knowledge base defaults and maps are applied, plus the other attributes.
"""

from pathlib import PurePosixPath
from unittest import TestCase

from python_org_downloads import PythonOrgArtifact


class ReleaseFormatTest(TestCase):
	"""Tests for the release type and format of artifacts
	Covers values filled in from "pattern_defaults", values translated by the maps (including flags becoming True), and captured values without a map, kept as they are.
	"""

	# file name -> (release type, release format)
	ARTIFACTS = {
		'Python-3.13.9.tar.xz': ('source-release', {'format': 'tarball_lzma'}),
		'Python-2.0.1.tgz': ('source-release', {'format': 'tarball_deflate'}),
		'Python-2.3.2.tar.bz2': ('source-release', {'format': 'tarball_bzip2'}),
		'python-3.13.9.exe': ('windows-release', {'arch': 'win32', 'format': 'executable'}),
		'python-3.13.9-amd64.exe': ('windows-release', {'arch': 'amd64', 'format': 'executable'}),
		'python-3.0a2.x86.msi': ('windows-release', {'arch': 'win32', 'format': 'installation_packages'}),
		'python-3.10.0-amd64-webinstall.exe': ('windows-release', {'arch': 'amd64', 'webinstall': True, 'format': 'executable'}),
		'python-3.11.0-embeddable-arm64.zip': ('windows-release', {'embed': True, 'arch': 'arm64', 'format': 'archive_deflate'}),
		'python-3.13.0t-amd64.zip': ('windows-release', {'free_threaded': True, 'arch': 'amd64', 'format': 'archive_deflate'}),
		'python-3.7.2.post1-embed-win32.zip': ('windows-release', {'post_build': 'post1', 'embed': True, 'arch': 'win32', 'format': 'archive_deflate'}),
		'Python-2.3.2-1.exe': ('windows-release', {'post_build': '1', 'arch': 'win32', 'format': 'executable'}),
		'python-2.4.2-pdb.zip': ('windows-support', {'pdb': True, 'format': 'archive_deflate'}),
		'python-2.7.1.amd64-pdb.zip': ('windows-support', {'arch': 'amd64', 'pdb': True, 'format': 'archive_deflate'}),
		'python-3.14.10t-test-win32.zip': ('windows-support', {'free_threaded': True, 'test': True, 'arch': 'win32', 'format': 'archive_deflate'}),
		'Python-2.1-Debug.zip': ('windows-support', {'debug': True, 'format': 'archive_deflate'}),
		'python-3.13.9-macos11.pkg': ('macos-release', {'min_macos': '11', 'format': 'installer_package'}),
		'python-2.6.5-macosx10.3-2010-03-24.dmg': ('macos-release', {'min_macos': '10.3', 'build_date': '2010-03-24', 'format': 'disk_image'}),
		'python-3.13.0rc1-no-lto-macos11.pkg': ('macos-release', {'options': 'no-lto', 'min_macos': '11', 'format': 'installer_package'}),
		'python-3.14.5rc1_tcltk_903-macos11.pkg': ('macos-release', {'tcltk': '903', 'min_macos': '11', 'format': 'installer_package'}),
		'python-3.14.0-aarch64-linux-android.tar.gz': ('android-release', {'arch': 'arm64', 'format': 'tarball_deflate'}),
		'python-3.15.0-iOS-XCframework.tar.gz': ('ios-release', {'format': 'tarball_deflate'}),
	}

	def test_release_type_and_format(self):
		"""Test the type and the final format of real artifact names"""

		for file_name, (expected_type, expected_format) in self.ARTIFACTS.items():
			with self.subTest(file_name=file_name):
				artifact = PythonOrgArtifact(file_name)
				self.assertEqual(artifact.release_type, expected_type)
				self.assertEqual(artifact.release_format, expected_format)

	def test_every_type_covered(self):
		"""Test the samples above cover every artifact type in the knowledge base"""

		self.assertEqual({release_type for release_type, release_format in self.ARTIFACTS.values()}, set(PythonOrgArtifact.KNOWLEDGE_BASE))


class ArtifactAttributesTest(TestCase):
	"""Tests for the other artifact attributes"""

	def test_path_and_version(self):
		"""Test the artifact is its path (under the parent path), with its version attached"""

		artifact = PythonOrgArtifact('Python-3.14.0rc2.tar.xz', parent_path='3.14.0')
		self.assertEqual(artifact, PurePosixPath('3.14.0/Python-3.14.0rc2.tar.xz'))
		self.assertEqual(artifact.name, 'Python-3.14.0rc2.tar.xz')
		self.assertEqual(artifact.release_version, (3, 14, 0, 'candidate', 2))

	def test_is_final(self):
		"""Test is_final tells final releases from pre-releases"""

		self.assertTrue(PythonOrgArtifact('Python-3.14.0.tar.xz').is_final)
		self.assertFalse(PythonOrgArtifact('Python-3.14.0rc2.tar.xz').is_final)
		self.assertFalse(PythonOrgArtifact('Python-3.15.0a1.tar.xz').is_final)

	def test_related(self):
		"""Test the related files are the extensions of the links that extend the artifact name, and only those"""

		artifact = PythonOrgArtifact('Python-3.13.9.tar.xz', parent_path='3.13.9')
		self.assertIsNone(artifact.related)
		artifact.detect_related_from_links(['../', 'Python-3.13.9.tar.xz', 'Python-3.13.9.tar.xz.asc', 'Python-3.13.9.tar.xz.sigstore', 'Python-3.13.9.tgz', 'Python-3.13.9.tgz.asc'])
		self.assertEqual(artifact.related, ['.asc', '.sigstore'])
