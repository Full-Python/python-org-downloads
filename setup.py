#!python
"""Setuptools build script
Supplies the metadata that pyproject.toml declares as "dynamic" (version, description, and readme), taken from the package itself by simplifiedapp's object_metadata: the version from __version__, the description from the first line of the package docstring, and the long description (readme) from the rest of it.

Importing the package runs its imports, so the build environment needs every runtime dependency too: keep [build-system].requires in pyproject.toml in sync with [project].dependencies.
"""

from setuptools import setup

from simplifiedapp import object_metadata

import python_org_downloads

setup(**object_metadata(python_org_downloads))
