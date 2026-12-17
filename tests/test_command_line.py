#!python
"""Tests for the command line
Runs the package as a script ("python -m python_org_downloads") in a subprocess, with commands that don't need the network.
"""

from pathlib import Path
from subprocess import run
from sys import executable
from unittest import TestCase

from python_org_downloads import __version__


class CommandLineTest(TestCase):
	"""Tests for the command line entry point
	Besides the output, stderr must be empty: simplifiedapp introspects everything in the package namespace to build the parser, and anything it can't handle there logs tracebacks on every call (like "from bs4 import BeautifulSoup" does).
	"""

	PROJECT_ROOT = Path(__file__).resolve().parent.parent

	def run_cli(self, *arguments):
		"""Run the command line with the provided arguments

		:param arguments: the command line arguments
		:type arguments: str
		:return: the finished process, with its output captured as text
		:rtype: subprocess.CompletedProcess
		"""

		return run([executable, '-m', 'python_org_downloads', *arguments], cwd=self.PROJECT_ROOT, capture_output=True, text=True, timeout=60)

	def test_version(self):
		"""Test --version prints the package version, cleanly"""

		process = self.run_cli('--version')
		self.assertEqual(process.returncode, 0)
		self.assertEqual(process.stdout.strip(), __version__)
		self.assertEqual(process.stderr, '')

	def test_class_help(self):
		"""Test the class help lists the public methods, cleanly"""

		process = self.run_cli('PythonOrgDownloads', '--help')
		self.assertEqual(process.returncode, 0)
		for method in ('download_artifact', 'download_release', 'latest_version', 'list_all_release_artifacts', 'list_release_versions', 'list_version_artifacts', 'report_all_release_artifacts', 'report_version_artifacts'):
			with self.subTest(method=method):
				self.assertIn(method, process.stdout)
		self.assertEqual(process.stderr, '')
