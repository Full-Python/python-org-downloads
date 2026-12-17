#!python
"""Tests for the load_artifacts_kb decorator
The mechanics (loading and compiling) are tested against fixture knowledge bases, and the shipped knowledge base is tested through the behavior of its compiled patterns, which should hold regardless of how the patterns are written in the data file.
"""

from json import dump as json_dump
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from regex import error as regex_error

import python_org_downloads
from python_org_downloads import DATA_DIRECTORY_NAME, PythonOrgArtifact, load_artifacts_kb


class LoadArtifactsKBMechanicsTest(TestCase):
	"""Tests for the decorator mechanics
	The package resources are redirected to a temporary directory holding fixture knowledge bases.
	"""

	FIXTURE_KB = {
		'plain-type': {
			'pattern': r'^-(?P<flavor>vanilla|chocolate)\.(?P<format>txt)$',
			'pattern_defaults': {'flavor': 'vanilla'},
			'map': {
				'format': {'txt': 'plain_text'},
			},
		},
		'other-type': {
			'pattern': r'^\.dat$',
		},
		'listed-type': {
			'pattern': r'^(?:-(?P<flavor>\L<flavor>))?\.(?P<format>\L<format>)$',
			'map': {
				'format': {'tar.gz': 'tarball', 'tgz': 'tarball'},
				'flavor': {'vanilla': 'plain', 'vanilla-bean': 'fancy'},
				'unreferenced': {'whatever': True},
			},
		},
	}

	def setUp(self):
		"""Fixture setup
		Creates a temporary package root with a data directory and redirects the module's resource lookup to it.
		"""

		temporary_directory = TemporaryDirectory()
		self.addCleanup(temporary_directory.cleanup)
		self.package_root = Path(temporary_directory.name)
		(self.package_root / DATA_DIRECTORY_NAME).mkdir()
		self.write_kb('artifacts_kb.json', self.FIXTURE_KB)

		resource_patcher = patch.object(python_org_downloads, 'resource_files', return_value=self.package_root)
		resource_patcher.start()
		self.addCleanup(resource_patcher.stop)

	def write_kb(self, file_name, content):
		"""Write a fixture knowledge base
		Dumps the content as JSON into the temporary data directory.

		:param file_name: the name of the file inside the data directory
		:type file_name: str
		:param content: the knowledge base content
		:type content: dict
		:return: Nothing, it writes the file
		:rtype: None
		"""

		with (self.package_root / DATA_DIRECTORY_NAME / file_name).open('wt') as kb_file:
			json_dump(content, kb_file)

	@staticmethod
	def make_class():
		"""Make a class to decorate
		A fresh class each time, so attributes set by one test don't leak into another.

		:return: an undecorated class
		:rtype: type
		"""

		class Decorated:
			"""Class to decorate"""

		return Decorated

	def test_returns_the_same_class(self):
		"""Test the decorator returns the decorated class itself (not a wrapper or a subclass)"""

		original_class = self.make_class()
		self.assertIs(load_artifacts_kb(original_class), original_class)

	def test_sets_knowledge_base_with_every_type(self):
		"""Test the KNOWLEDGE_BASE attribute is set with an entry for each artifact type in the file"""

		decorated = load_artifacts_kb(self.make_class())
		self.assertEqual(set(decorated.KNOWLEDGE_BASE), set(self.FIXTURE_KB))

	def test_keeps_map_and_defaults(self):
		"""Test the map and pattern_defaults data reach the class untouched"""

		decorated = load_artifacts_kb(self.make_class())
		self.assertEqual(decorated.KNOWLEDGE_BASE['plain-type']['map'], self.FIXTURE_KB['plain-type']['map'])
		self.assertEqual(decorated.KNOWLEDGE_BASE['plain-type']['pattern_defaults'], self.FIXTURE_KB['plain-type']['pattern_defaults'])

	def test_compiles_patterns(self):
		"""Test every artifact type gets a compiled pattern that works on its own sample"""

		decorated = load_artifacts_kb(self.make_class())
		self.assertEqual(decorated.KNOWLEDGE_BASE['plain-type']['pattern'].match('-chocolate.txt').groupdict(), {'flavor': 'chocolate', 'format': 'txt'})
		self.assertIsNotNone(decorated.KNOWLEDGE_BASE['other-type']['pattern'].match('.dat'))
		self.assertIsNone(decorated.KNOWLEDGE_BASE['other-type']['pattern'].match('.txt'))

	def test_named_lists_match_map_keys(self):
		"""Test a named list in a pattern matches the keys of the map with the same name"""

		pattern = load_artifacts_kb(self.make_class()).KNOWLEDGE_BASE['listed-type']['pattern']
		self.assertEqual(pattern.match('.tgz').groupdict(), {'flavor': None, 'format': 'tgz'})
		self.assertEqual(pattern.match('-vanilla.tar.gz').groupdict(), {'flavor': 'vanilla', 'format': 'tar.gz'})
		self.assertIsNone(pattern.match('.zip'))

	def test_named_lists_match_literally(self):
		"""Test map keys are matched literally: regex metacharacters in them (like ".") are not special"""

		pattern = load_artifacts_kb(self.make_class()).KNOWLEDGE_BASE['listed-type']['pattern']
		self.assertIsNone(pattern.match('.tarxgz'))

	def test_named_lists_prefer_full_key(self):
		"""Test a key that's a prefix of another key doesn't cut the match short"""

		pattern = load_artifacts_kb(self.make_class()).KNOWLEDGE_BASE['listed-type']['pattern']
		self.assertEqual(pattern.match('-vanilla-bean.tgz').groupdict(), {'flavor': 'vanilla-bean', 'format': 'tgz'})

	def test_named_list_without_map(self):
		"""Test a named list with no matching map fails when loading"""

		self.write_kb('broken_kb.json', {'broken-type': {'pattern': r'^\.(?P<format>\L<format>)$'}})
		self.assertRaises(regex_error, load_artifacts_kb, self.make_class(), kb_file_name='broken_kb.json')

	def test_custom_kb_file_name(self):
		"""Test the kb_file_name parameter selects the file to load"""

		custom_kb = {'custom-type': {'pattern': r'^\.custom$'}}
		self.write_kb('custom_kb.json', custom_kb)
		decorated = load_artifacts_kb(self.make_class(), kb_file_name='custom_kb.json')
		self.assertEqual(set(decorated.KNOWLEDGE_BASE), {'custom-type'})
		self.assertIsNotNone(decorated.KNOWLEDGE_BASE['custom-type']['pattern'].match('.custom'))

	def test_missing_kb_file(self):
		"""Test a missing knowledge base file raises FileNotFoundError"""

		self.assertRaises(FileNotFoundError, load_artifacts_kb, self.make_class(), kb_file_name='missing_kb.json')


class ShippedKnowledgeBaseTest(TestCase):
	"""Tests for the knowledge base shipped with the package
	Exercises the compiled patterns on PythonOrgArtifact with the "extra" part (what's left after the version) of real python.org artifact names.
	"""

	ARTIFACT_TYPES = {'source-release', 'macos-release', 'windows-release', 'windows-support', 'android-release', 'ios-release'}

	# extra -> {artifact type -> non-empty groups} for every artifact type whose pattern matches; one sample per naming pattern found on python.org (digits aside), with the file it came from
	MATCHING_EXTRAS = {
		'-Debug.zip': {'windows-support': {'debug': 'Debug', 'format': 'zip'}},  # Python-2.0.1-Debug.zip
		'-1.exe': {'windows-release': {'post_build': '1', 'format': 'exe'}},  # Python-2.3.2-1.exe
		'-aarch64-linux-android.tar.gz': {'android-release': {'arch': 'aarch64', 'format': 'tar.gz'}},  # python-3.14.0-aarch64-linux-android.tar.gz
		'-amd64-webinstall.exe': {'windows-release': {'arch': 'amd64', 'webinstall': 'webinstall', 'format': 'exe'}},  # python-3.10.0-amd64-webinstall.exe
		'-amd64.exe': {'windows-release': {'arch': 'amd64', 'format': 'exe'}},  # python-3.10.0-amd64.exe
		'-amd64.zip': {'windows-release': {'arch': 'amd64', 'format': 'zip'}},  # python-3.11.0-amd64.zip
		'-arm64.exe': {'windows-release': {'arch': 'arm64', 'format': 'exe'}},  # python-3.11.0-arm64.exe
		'-arm64.zip': {'windows-release': {'arch': 'arm64', 'format': 'zip'}},  # python-3.11.0-arm64.zip
		'-embed-amd64.exe': {'windows-release': {'embed': 'embed', 'arch': 'amd64', 'format': 'exe'}},  # python-3.5.0a4-embed-amd64.exe
		'-embed-amd64.zip': {'windows-release': {'embed': 'embed', 'arch': 'amd64', 'format': 'zip'}},  # python-3.10.0-embed-amd64.zip
		'-embed-arm64.zip': {'windows-release': {'embed': 'embed', 'arch': 'arm64', 'format': 'zip'}},  # python-3.10.0-embed-arm64.zip
		'-embed-win32.exe': {'windows-release': {'embed': 'embed', 'arch': 'win32', 'format': 'exe'}},  # python-3.5.0a4-embed-win32.exe
		'-embed-win32.zip': {'windows-release': {'embed': 'embed', 'arch': 'win32', 'format': 'zip'}},  # python-3.10.0-embed-win32.zip
		'-embeddable-amd64.zip': {'windows-release': {'embed': 'embeddable', 'arch': 'amd64', 'format': 'zip'}},  # python-3.11.0-embeddable-amd64.zip
		'-embeddable-arm64.zip': {'windows-release': {'embed': 'embeddable', 'arch': 'arm64', 'format': 'zip'}},  # python-3.11.0-embeddable-arm64.zip
		'-embeddable-win32.zip': {'windows-release': {'embed': 'embeddable', 'arch': 'win32', 'format': 'zip'}},  # python-3.11.0-embeddable-win32.zip
		'-iOS-XCframework.tar.gz': {'ios-release': {'format': 'tar.gz'}},  # python-3.15.0-iOS-XCframework.tar.gz
		'-macos11.0.pkg': {'macos-release': {'min_macos': '11.0', 'format': 'pkg'}},  # python-3.10.0a3-macos11.0.pkg
		'-macos11.pkg': {'macos-release': {'min_macos': '11', 'format': 'pkg'}},  # python-3.10.0-macos11.pkg
		'-macosx.dmg': {'macos-release': {'format': 'dmg'}},  # python-2.5-macosx.dmg
		'-macosx2006-10-18.dmg': {'macos-release': {'build_date': '2006-10-18', 'format': 'dmg'}},  # python-2.4.4-macosx2006-10-18.dmg
		'-macosx10.3-2010-03-24.dmg': {'macos-release': {'min_macos': '10.3', 'build_date': '2010-03-24', 'format': 'dmg'}},  # python-2.6.5-macosx10.3-2010-03-24.dmg
		'-macosx10.3.dmg': {'macos-release': {'min_macos': '10.3', 'format': 'dmg'}},  # python-2.6.6-macosx10.3.dmg
		'-macosx10.5.pkg': {'macos-release': {'min_macos': '10.5', 'format': 'pkg'}},  # python-2.7.10-macosx10.5.pkg
		'-macosx10.6_rev1.dmg': {'macos-release': {'min_macos': '10.6', 'revision': 'rev1', 'format': 'dmg'}},  # python-2.7.6rc1-macosx10.6_rev1.dmg
		'-no-lto-macos11.pkg': {'macos-release': {'options': 'no-lto', 'min_macos': '11', 'format': 'pkg'}},  # python-3.13.0rc1-no-lto-macos11.pkg
		'-pdb.zip': {'windows-support': {'pdb': 'pdb', 'format': 'zip'}},  # python-2.4.2-pdb.zip
		'-test-amd64.zip': {'windows-support': {'test': 'test', 'arch': 'amd64', 'format': 'zip'}},  # python-3.11.0-test-amd64.zip
		'-test-arm64.zip': {'windows-support': {'test': 'test', 'arch': 'arm64', 'format': 'zip'}},  # python-3.11.0-test-arm64.zip
		'-test-win32.zip': {'windows-support': {'test': 'test', 'arch': 'win32', 'format': 'zip'}},  # python-3.11.0-test-win32.zip
		'-webinstall.exe': {'windows-release': {'webinstall': 'webinstall', 'format': 'exe'}},  # python-3.10.0-webinstall.exe
		'-win32.zip': {'windows-release': {'arch': 'win32', 'format': 'zip'}},  # python-3.11.0-win32.zip
		'-x86_64-linux-android.tar.gz': {'android-release': {'arch': 'x86_64', 'format': 'tar.gz'}},  # python-3.14.0-x86_64-linux-android.tar.gz
		'.amd64-pdb.zip': {'windows-support': {'arch': 'amd64', 'pdb': 'pdb', 'format': 'zip'}},  # python-2.7.1.amd64-pdb.zip
		'.amd64.msi': {'windows-release': {'arch': 'amd64', 'format': 'msi'}},  # python-2.5.amd64.msi
		'.dmg': {'macos-release': {'format': 'dmg'}},  # python-3.1.dmg
		'.exe': {'windows-release': {'format': 'exe'}},  # Python-2.0.1.exe
		'.ia64.msi': {'windows-release': {'arch': 'ia64', 'format': 'msi'}},  # python-2.4.ia64.msi
		'.msi': {'windows-release': {'format': 'msi'}},  # python-2.4.msi
		'.post1-embed-amd64.zip': {'windows-release': {'post_build': 'post1', 'embed': 'embed', 'arch': 'amd64', 'format': 'zip'}},  # python-3.7.2.post1-embed-amd64.zip
		'.post1-embed-win32.zip': {'windows-release': {'post_build': 'post1', 'embed': 'embed', 'arch': 'win32', 'format': 'zip'}},  # python-3.7.2.post1-embed-win32.zip
		'.tar.bz2': {'source-release': {'format': 'tar.bz2'}},  # Python-2.3.2.tar.bz2
		'.tar.gz': {'source-release': {'format': 'tar.gz'}},  # Python-0.9.1.tar.gz
		'.tar.xz': {'source-release': {'format': 'tar.xz'}},  # Python-2.6.8.tar.xz
		'.tgz': {'source-release': {'format': 'tgz'}},  # Python-2.0.1.tgz
		'.x86.msi': {'windows-release': {'arch': 'x86', 'format': 'msi'}},  # python-3.0a2.x86.msi
		'_macosx10.3.dmg': {'macos-release': {'min_macos': '10.3', 'format': 'dmg'}},  # python-2.6.4_macosx10.3.dmg
		'_tcltk_903-macos11.pkg': {'macos-release': {'tcltk': '903', 'min_macos': '11', 'format': 'pkg'}},  # python-3.14.5rc1_tcltk_903-macos11.pkg
		'post2-macos11.pkg': {'macos-release': {'post_build': 'post2', 'min_macos': '11', 'format': 'pkg'}},  # python-3.10.0post2-macos11.pkg
		't-amd64.zip': {'windows-release': {'free_threaded': 't', 'arch': 'amd64', 'format': 'zip'}},  # python-3.13.0t-amd64.zip
		't-arm64.zip': {'windows-release': {'free_threaded': 't', 'arch': 'arm64', 'format': 'zip'}},  # python-3.13.0t-arm64.zip
		't-embeddable-amd64.zip': {'windows-release': {'free_threaded': 't', 'embed': 'embeddable', 'arch': 'amd64', 'format': 'zip'}},  # python-3.14.10t-embeddable-amd64.zip
		't-embeddable-arm64.zip': {'windows-release': {'free_threaded': 't', 'embed': 'embeddable', 'arch': 'arm64', 'format': 'zip'}},  # python-3.14.10t-embeddable-arm64.zip
		't-embeddable-win32.zip': {'windows-release': {'free_threaded': 't', 'embed': 'embeddable', 'arch': 'win32', 'format': 'zip'}},  # python-3.14.10t-embeddable-win32.zip
		't-test-amd64.zip': {'windows-support': {'free_threaded': 't', 'test': 'test', 'arch': 'amd64', 'format': 'zip'}},  # python-3.14.10t-test-amd64.zip
		't-test-arm64.zip': {'windows-support': {'free_threaded': 't', 'test': 'test', 'arch': 'arm64', 'format': 'zip'}},  # python-3.14.10t-test-arm64.zip
		't-test-win32.zip': {'windows-support': {'free_threaded': 't', 'test': 'test', 'arch': 'win32', 'format': 'zip'}},  # python-3.14.10t-test-win32.zip
		't-win32.zip': {'windows-release': {'free_threaded': 't', 'arch': 'win32', 'format': 'zip'}},  # python-3.13.0t-win32.zip
	}

	NON_MATCHING_EXTRAS = (
		'',
		'.tar.lz',
		'.tarxgz',
		'.exe.asc',
		'-amd64.dmg',
		'-sparc.exe',
		'-x86_64-linux-android.zip',
	)

	@staticmethod
	def matches(extra):
		"""Match an extra against every artifact type
		Collects the non-empty groups for every artifact type whose pattern matches.

		:param extra: the extra content left after the version in an artifact name
		:type extra: str
		:return: the matched groups by artifact type
		:rtype: dict[str, dict[str, str]]
		"""

		result = {}
		for artifact_type, type_details in PythonOrgArtifact.KNOWLEDGE_BASE.items():
			matched = type_details['pattern'].match(extra)
			if matched is not None:
				result[artifact_type] = {key: value for key, value in matched.groupdict().items() if value is not None}
		return result

	def test_artifact_types(self):
		"""Test the shipped knowledge base has the expected artifact types"""

		self.assertEqual(set(PythonOrgArtifact.KNOWLEDGE_BASE), self.ARTIFACT_TYPES)

	def test_matching_extras(self):
		"""Test real artifact extras match the expected artifact types with the expected groups"""

		for extra, expected in self.MATCHING_EXTRAS.items():
			with self.subTest(extra=extra):
				self.assertEqual(self.matches(extra), expected)

	def test_non_matching_extras(self):
		"""Test unknown extensions, architectures, and malformed extras match no artifact type"""

		for extra in self.NON_MATCHING_EXTRAS:
			with self.subTest(extra=extra):
				self.assertEqual(self.matches(extra), {})

	def test_every_mapped_value_is_covered(self):
		"""Test every value in the "format" and "arch" maps shows up in the matching samples
		Guards the samples above: a value added to a map should come with a sample proving the pattern picks it up.
		"""

		for artifact_type, type_details in PythonOrgArtifact.KNOWLEDGE_BASE.items():
			for group in ('format', 'arch'):
				for value in type_details.get('map', {}).get(group, {}):
					with self.subTest(artifact_type=artifact_type, group=group, value=value):
						matched_values = {groups.get(group) for expected in self.MATCHING_EXTRAS.values() for current_type, groups in expected.items() if current_type == artifact_type}
						self.assertIn(value, matched_values)
