#!python
"""Tests for NormalizedPythonVersion
Parsing versions out of distribution file and directory names (samples are real python.org names), building them directly, and their ordering.
"""

from pathlib import PurePosixPath
from random import Random
from unittest import TestCase

from python_org_downloads import InvalidVersionStringError, NormalizedPythonVersion


class FromDistributionFileTest(TestCase):
	"""Tests for NormalizedPythonVersion.from_distribution_file"""

	# file name -> (version, extra)
	VALID_FILES = {
		'Python-2.0.1.tgz': ((2, 0, 1, 'final', 0), '.tgz'),
		'python-3.14.5-amd64.exe': ((3, 14, 5, 'final', 0), '-amd64.exe'),
		'Python-2.1.exe': ((2, 1, 0, 'final', 0), '.exe'),
		'python-2.4.ia64.msi': ((2, 4, 0, 'final', 0), '.ia64.msi'),
		'Python-0.9.1.tar.gz': ((0, 9, 1, 'final', 0), '.tar.gz'),
		'python1.0.1.tar.gz': ((1, 0, 1, 'final', 0), '.tar.gz'),
		'python1.1.tar.gz': ((1, 1, 0, 'final', 0), '.tar.gz'),
		'Python-3.0a1.tgz': ((3, 0, 0, 'alpha', 1), '.tgz'),
		'Python-3.10.0a1.tar.xz': ((3, 10, 0, 'alpha', 1), '.tar.xz'),
		'python-3.10.0b2-amd64.exe': ((3, 10, 0, 'beta', 2), '-amd64.exe'),
		'python-1.5.2b1.tar.gz': ((1, 5, 2, 'beta', 1), '.tar.gz'),
		'Python-2.4.3c1.tgz': ((2, 4, 3, 'candidate', 1), '.tgz'),
		'python-2.0c1.tar.gz': ((2, 0, 0, 'candidate', 1), '.tar.gz'),
		'Python-2.6.3rc1.tar.bz2': ((2, 6, 3, 'candidate', 1), '.tar.bz2'),
		'python-3.15.0rc3-iOS-XCframework.tar.gz': ((3, 15, 0, 'candidate', 3), '-iOS-XCframework.tar.gz'),
		'python-3.13.0t-amd64.zip': ((3, 13, 0, 'final', 0), 't-amd64.zip'),
		'python-3.14.10t-embeddable-win32.zip': ((3, 14, 10, 'final', 0), 't-embeddable-win32.zip'),
		'python-3.10.0post2-macos11.pkg': ((3, 10, 0, 'final', 0), 'post2-macos11.pkg'),
	}

	INVALID_FILES = (
		'python3145.chm',
		'README.html',
		'Python-3.14.5.tar.xz.asc',
		'Python-3.14.5.tar.xz.sigstore',
		'python-3.14.5x1.exe',
		'Python-3.tar.xz',
		'jython-2.7.0.tar.gz',
		'../',
		'',
	)

	def test_valid_files(self):
		"""Test the version and the extra parsed from real artifact names"""

		for file_name, (expected_version, expected_extra) in self.VALID_FILES.items():
			with self.subTest(file_name=file_name):
				version, extra = NormalizedPythonVersion.from_distribution_file(file_name)
				self.assertEqual(version, expected_version)
				self.assertEqual(extra, expected_extra)

	def test_version_attributes(self):
		"""Test the components are also available as attributes, with the right types"""

		version, extra = NormalizedPythonVersion.from_distribution_file('Python-3.10.0a1.tar.xz')
		self.assertEqual((version.major, version.minor, version.micro, version.releaselevel, version.serial), (3, 10, 0, 'alpha', 1))
		self.assertIsInstance(version.serial, int)

	def test_path(self):
		"""Test the path points to the file, under the parent path when provided"""

		version, extra = NormalizedPythonVersion.from_distribution_file('python-3.14.5-amd64.exe')
		self.assertEqual(version.path, PurePosixPath('python-3.14.5-amd64.exe'))
		version, extra = NormalizedPythonVersion.from_distribution_file('python-3.14.5-amd64.exe', parent_path='3.14.5')
		self.assertEqual(version.path, PurePosixPath('3.14.5/python-3.14.5-amd64.exe'))

	def test_invalid_files(self):
		"""Test names that aren't artifacts raise InvalidVersionStringError"""

		for file_name in self.INVALID_FILES:
			with self.subTest(file_name=file_name):
				self.assertRaises(InvalidVersionStringError, NormalizedPythonVersion.from_distribution_file, file_name)


class FromDistributionDirectoryTest(TestCase):
	"""Tests for NormalizedPythonVersion.from_distribution_directory"""

	VALID_DIRECTORIES = {
		'3.14.5/': (3, 14, 5),
		'2.0.1/': (2, 0, 1),
		'2.1/': (2, 1, 0),
		'3.0/': (3, 0, 0),
	}

	INVALID_DIRECTORIES = (
		'3.14.5',
		'3/',
		'doc/',
		'src/',
		'win32/',
		'../',
		'',
	)

	def test_valid_directories(self):
		"""Test directory names give 3-item versions"""

		for directory, expected_version in self.VALID_DIRECTORIES.items():
			with self.subTest(directory=directory):
				version = NormalizedPythonVersion.from_distribution_directory(directory)
				self.assertEqual(version, expected_version)
				self.assertEqual(len(version), 3)

	def test_path(self):
		"""Test the path points to the directory, under the parent path when provided"""

		self.assertEqual(NormalizedPythonVersion.from_distribution_directory('3.14.5/').path, PurePosixPath('3.14.5'))
		self.assertEqual(NormalizedPythonVersion.from_distribution_directory('3.14.5/', parent_path='mirror').path, PurePosixPath('mirror/3.14.5'))

	def test_invalid_directories(self):
		"""Test entries that aren't release directories raise InvalidVersionStringError"""

		for directory in self.INVALID_DIRECTORIES:
			with self.subTest(directory=directory):
				self.assertRaises(InvalidVersionStringError, NormalizedPythonVersion.from_distribution_directory, directory)


class ConstructorTest(TestCase):
	"""Tests for building versions directly"""

	def test_three_items(self):
		"""Test a version without release level is a 3-item tuple with no path"""

		version = NormalizedPythonVersion(3, 14, 5)
		self.assertEqual(version, (3, 14, 5))
		self.assertEqual(len(version), 3)
		self.assertIsNone(version.path)
		self.assertFalse(hasattr(version, 'releaselevel'))

	def test_five_items(self):
		"""Test a version with release level and serial is a 5-item tuple"""

		version = NormalizedPythonVersion(3, 14, 5, 'candidate', 2)
		self.assertEqual(version, (3, 14, 5, 'candidate', 2))
		self.assertEqual(version.releaselevel, 'candidate')

	def test_numbers_from_strings(self):
		"""Test numeric components given as strings (like from the command line) become ints"""

		self.assertEqual(NormalizedPythonVersion('3', '14', '5', 'alpha', '1'), (3, 14, 5, 'alpha', 1))

	def test_invalid_release_level(self):
		"""Test a release level outside the known ones raises ValueError"""

		self.assertRaises(ValueError, NormalizedPythonVersion, 3, 14, 5, 'gamma', 1)

	def test_release_level_without_serial(self):
		"""Test a release level without a serial raises ValueError"""

		self.assertRaises(ValueError, NormalizedPythonVersion, 3, 14, 5, 'alpha')

	def test_rebuild_simplified(self):
		"""Test the simplified version keeps the 3 numbers and the path, and matches the directory version"""

		version, extra = NormalizedPythonVersion.from_distribution_file('Python-3.14.0rc2.tar.xz', parent_path='3.14.0')
		simplified = version.rebuild_simplified()
		self.assertEqual(simplified, (3, 14, 0))
		self.assertEqual(len(simplified), 3)
		self.assertEqual(simplified.path, version.path)
		self.assertEqual(simplified, NormalizedPythonVersion.from_distribution_directory('3.14.0/'))


class OrderingTest(TestCase):
	"""Tests for sorting versions
	Versions are compared as plain tuples, so the release levels sort by their names.
	"""

	def test_release_level_names_sort_semantically(self):
		"""Test the release level names happen to be in alphabetical order; the ordering of versions depends on it"""

		semantic_order = ['alpha', 'beta', 'candidate', 'final']
		self.assertEqual(set(NormalizedPythonVersion.RELEASELEVEL_MAP.values()), set(semantic_order))
		self.assertEqual(sorted(semantic_order), semantic_order)

	def test_sorting(self):
		"""Test a shuffled list of versions sorts in release order: numerically, then pre-releases before the final"""

		expected = [
			NormalizedPythonVersion(3, 9, 0, 'final', 0),
			NormalizedPythonVersion(3, 10, 0, 'alpha', 1),
			NormalizedPythonVersion(3, 10, 0, 'alpha', 2),
			NormalizedPythonVersion(3, 10, 0, 'beta', 1),
			NormalizedPythonVersion(3, 10, 0, 'candidate', 1),
			NormalizedPythonVersion(3, 10, 0, 'final', 0),
			NormalizedPythonVersion(3, 10, 1, 'final', 0),
		]
		shuffled = expected.copy()
		Random(0).shuffle(shuffled)
		self.assertEqual(sorted(shuffled), expected)
