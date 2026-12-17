# python-org-downloads
Programmatically access the artifacts available in the download site at python.org

The goal is to identify and retrieve Python distributions: the installers for Windows and macOS, the source tarballs to build from, and the Android and iOS packages. Accompanying files (signatures, debug symbols, help files, etc.) are a lower priority.

## PythonOrgDownloads
The main entrypoint would be the `PythonOrgDownloads` class, which contains the helper methods.

<a name="list_release_versions"></a>
### list_release_versions(cls, final_only=True)

Will generate a list with all the versions (3 items tuple version) present on the repository. The `releaselevel` could be anything, so you shouldn't trust this list further than "there is at least 1 release of some kind for each version present". It pulls most of the information from the list of directories on the root, so it's a fairly cheap function.

The `final_only` flag will limit the list to only `final` versions. With this, it will iterate from the bottom up, removing them from the list until it finds a `final` artifact. This raises the cost of the function, since it has to parse at least 1 extra directory and process all its content. Without the flag, every version of every artifact is reported, as 5 items tuples (pre-releases included).

<a name="list_version_artifacts"></a>
### list_version_artifacts(cls, major, minor, micro=0, final_only=True)

Returns a list of [artifacts](#artifacts) that match the provided version. With the `final_only` flag the list is limited to artifacts with the `final` release level only. A version without a release directory raises `ValueError`. Versions up to 2.0.0 come from the legacy `src/` directory.

<a name="download_artifact"></a>
### download_artifact(cls, artifact, stream_chunk_size=1048576, destination_dir='.', overwrite=False)

Downloads the requested artifact to the provided `destination_dir`. If `destination_dir` is None, then it will download to a temp directory (created using mkdtemp). If `overwrite` is False and a file already exists, it will return the path to such file without doing much else.

The content is written to a `<name>.part` file, which replaces the final file only once the transfer completes. An interrupted download raises the error and leaves no truncated file behind (and, when overwriting, the existing file is left untouched).

The `stream_chunk_size` value is fed to [iter_content (`stream=True`)](https://requests.readthedocs.io/en/latest/api/#requests.Response.iter_content) which can be tweaked to improve the transfer speed and memory consumption.

<a name="download_release"></a>
### download_release(cls, major, minor, micro=0, releaselevel='final', serial=0, artifact_type='source-release', artifact_format={'format': 'tarball_lzma'}, stream_chunk_size=1048576, destination_dir='.', overwrite=False)

Downloads the related artifact to the provided `destination_dir`. The `major`, `minor`, and `micro` parameters are used to get an initial list of artifacts using [list_version_artifacts](#list_version_artifacts). Then the list is further filtered using the `releaselevel`, `serial`, `artifact_type`, and `artifact_format` parameters. The artifact identified at this point is then downloaded using the [download_artifact](#download_artifact) method. If nothing matches, it raises `ValueError`.

The `artifact_format` must match the artifact's `release_format` exactly (see [artifacts](#artifacts)); that's what tells similar artifacts apart. For example, for the Windows installers of 3.13.9:
```python
PythonOrgDownloads.download_release(3, 13, 9, artifact_type='windows-release', artifact_format={'arch': 'amd64', 'format': 'executable'})  # python-3.13.9-amd64.exe
PythonOrgDownloads.download_release(3, 13, 9, artifact_type='windows-release', artifact_format={'arch': 'amd64', 'format': 'executable', 'webinstall': True})  # python-3.13.9-amd64-webinstall.exe
PythonOrgDownloads.download_release(3, 13, 9, artifact_type='windows-release', artifact_format={'arch': 'win32', 'format': 'executable'})  # python-3.13.9.exe
```
When in doubt, look at the `release_format` of the artifacts reported by [list_version_artifacts](#list_version_artifacts) (or the "Format" column of [report_version_artifacts](#report_version_artifacts)).

<a name="latest_version"></a>
### latest_version(cls, final_only=True, download_tarball=False)

Looks for the highest version available. With the `final_only` flag the search is narrowed down to artifacts with the `final` release level only. If the `download_tarball` flag is provided, then it will download the related tarball (honoring the release level and serial when the latest version is a pre-release) using the defaults of the [download_release](#download_release) method, which means it goes to the current directory. Release directories without applicable artifacts (like one created ahead of its first upload) are skipped; if none is left, it raises `ValueError`.

<a name="list_all_release_artifacts"></a>
### list_all_release_artifacts(cls, final_only=False)

If you want to know everything that lives in the repo, and you are not worried about spending a couple seconds waiting, you can get the exhaustive list with this method. With the `final_only` flag the search is narrowed down to artifacts with the `final` release level only.

<a name="artifacts"></a>
## Artifacts

The listing methods return `PythonOrgArtifact` objects: the artifact path (relative to the site root, like `3.13.9/python-3.13.9-amd64.exe`) with some extra attributes:
- `release_version`: a 5 items tuple `(major, minor, micro, releaselevel, serial)`, with `releaselevel` being one of `alpha`, `beta`, `candidate`, or `final`
- `release_type`: what kind of artifact it is (see below)
- `release_format`: a dict describing the artifact; it always includes `format` and, depending on the type, other details
- `related`: the extensions of the accompanying files found next to it, like `.asc`, `.sig`, or `.sigstore`

| Type | Formats | Other details |
|------|---------|---------------|
| `source-release` | `tarball_bzip2`, `tarball_deflate`, `tarball_lzma` | |
| `macos-release` | `disk_image`, `installer_package` | `post_build`, `options`, `tcltk`, `min_macos`, `build_date`, `revision` |
| `windows-release` | `archive_deflate`, `executable`, `installation_packages` | `post_build`, `free_threaded` (`True`), `embed` (`True`), `arch` (`amd64`, `arm64`, `ia64`, `win32`; `win32` when the name has none), `webinstall` (`True`) |
| `windows-support` | `archive_deflate` | `debug` (`True`), `free_threaded` (`True`), `test` (`True`), `arch` (`amd64`, `arm64`, `win32`), `pdb` (`True`) |
| `android-release` | `tarball_deflate` | `arch` (`arm64`, `x86_64`) |
| `ios-release` | `tarball_deflate` | |

`windows-support` holds files that accompany the Windows distributions: debug symbols (`pdb`), test suites (`test`), and the old debug builds (`debug`).

The types are identified with the patterns in the knowledge base (`python_org_downloads/data/artifacts_kb.json`). Each type has a `pattern` (a regular expression, compiled with the [regex](https://pypi.org/project/regex/) module) matching what's left of the file name after the version, a `map` translating the captured values, and optionally `pattern_defaults` for values missing from the name. A pattern refers to a map with a named list: `\L<format>` matches any key of the `format` map, literally.

## Errors and network

- Files that look like release artifacts but don't match any type in the knowledge base are skipped with a warning naming them (logged by the `python_org_downloads` logger), so a new naming scheme on the site doesn't break a whole listing. `PythonOrgArtifact` raises `UnknownArtifactFormatError` for them, and `InvalidVersionStringError` for names that aren't artifacts at all (both are `ValueError`).
- Every request uses the `PythonOrgDownloads.REQUEST_TIMEOUT` timeout: `(connect, read)` in seconds, where "read" is the longest wait for data (not for the whole transfer).
- HTTP errors (like a missing page or a server error) raise `requests.HTTPError` instead of being parsed as if they were a listing.

## Command line

You can leverage, up to a point, the integration with [simplifiedapp](https://pypi.org/project/simplifiedapp/) to use some of this from the command line. Assuming that your virtual environment is active you could do:
```
python -m python_org_downloads PythonOrgDownloads list_version_artifacts 3 13 --micro 9
```
You can `python -m python_org_downloads PythonOrgDownloads --help` your way around.

<a name="report_version_artifacts"></a>
### report_version_artifacts(cls, major, minor, micro=0)

This is a CLI oriented method that works with the results of [list_version_artifacts](#list_version_artifacts) but generates a prettier output, with a table, colors, and stuff.

<a name="report_all_release_artifacts"></a>
### report_all_release_artifacts(cls, final_only=False)

Is another CLI oriented method that works with the results of [list_all_release_artifacts](#list_all_release_artifacts) and puts it all in a prettier output, with a table, colors, and stuff.

## Development

The tests use `unittest` and don't need the network. Run them from the project root, discovering them in the `tests` folder (like the CI does):
```
python -m unittest discover -s tests
```
For coverage (configured in `pyproject.toml`, subprocesses included), install the `dev` extra and run:
```
python -m coverage run -m unittest discover -s tests
python -m coverage combine
python -m coverage report -m
```
