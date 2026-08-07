"""Release consistency, checked rather than remembered.

A version number in a Python package is stated in as many places as there are
readers of it, and the failure is always the same: the tag says one thing, the
changelog another, and the artefact a third. This module makes one of those
statements authoritative - ``veritas.__version__``, as text in
``src/veritas/__init__.py`` - and turns every other statement into something a
build can disagree with.

It is read from three directions:

* ``python -m tools.release check`` in the release workflow, with the tag;
* ``tests/test_release_metadata.py``, on every run of the suite, without one;
* ``docs/release.md``, which is the process this file mechanises.

The version is read as *text* rather than imported, so the check works in a
checkout where nothing is installed - which is the state a release workflow is
in before it builds anything.

Formatting lives here too, and for the same reason: ``FORMATTED_PATHS`` is the
one list of paths ``ruff format --check`` runs over, and a test asserts CI and
pre-commit both read it rather than restating it. Phases 0-7 predate formatter
adoption (``docs/progress.md`` debt 24), so the gate is scoped rather than
repository-wide, and the scope has to be impossible to drift.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Final

#: The repository root, found from this file rather than from the working
#: directory: a release check that only works from one directory is a release
#: check somebody will run from the wrong one.
REPOSITORY_ROOT: Final = Path(__file__).resolve().parent.parent

VERSION_FILE: Final = REPOSITORY_ROOT / "src" / "veritas" / "__init__.py"
DASHBOARD_MANIFEST: Final = REPOSITORY_ROOT / "web" / "package.json"
CHANGELOG: Final = REPOSITORY_ROOT / "CHANGELOG.md"

#: Where ``ruff format --check`` runs. Not the repository: phases 0-7 were
#: written before the formatter was adopted, and reformatting them is a separate
#: commit that has to be approved on its own terms rather than folded into a
#: release. Everything written from phase 8 onward is in scope.
FORMATTED_PATHS: Final = ("tools", "tests/unit/tools")

#: Files a reader of a released repository is entitled to find. Their absence is
#: a release defect rather than a documentation preference, which is why this
#: list is asserted rather than described.
REQUIRED_FILES: Final = (
    "CHANGELOG.md",
    "CODE_OF_CONDUCT.md",
    "CONTRIBUTING.md",
    "LICENSE",
    "README.md",
    "SECURITY.md",
)

_VERSION_PATTERN: Final = re.compile(r'^__version__ = "(?P<version>[^"]+)"$', re.MULTILINE)
_DASHBOARD_VERSION_PATTERN: Final = re.compile(
    r'^  "version": "(?P<version>[^"]+)",$', re.MULTILINE
)
_RELEASE_HEADING: Final = re.compile(
    r"^## \[(?P<version>\d+\.\d+\.\d+[^\]]*)\] - (?P<date>\d{4}-\d{2}-\d{2})$", re.MULTILINE
)
#: A released version, and nothing else. ``1.0.0rc1`` is a version PEP 440
#: accepts and this release process does not: a pre-release has no tag shape
#: agreed for it here, and inventing one during a release is how a tag ends up
#: meaning something nobody wrote down.
_SEMVER: Final = re.compile(r"^\d+\.\d+\.\d+$")


@dataclass(frozen=True, slots=True)
class Release:
    """One dated entry in the changelog."""

    version: str
    date: str


def declared_version() -> str:
    """Return the version ``src/veritas/__init__.py`` declares.

    Raises:
        ValueError: If the file does not declare exactly one ``__version__``.
    """
    matches = _VERSION_PATTERN.findall(VERSION_FILE.read_text(encoding="utf-8"))
    if len(matches) != 1:
        raise ValueError(
            f"{VERSION_FILE} must declare exactly one __version__; found {len(matches)}"
        )
    return str(matches[0])


def dashboard_version() -> str:
    """Return the version ``web/package.json`` declares.

    Read with a regular expression rather than ``json.loads`` on purpose: the
    manifest is also read by npm, which rewrites it, and a check that tolerated
    a reordered file would tolerate a reordered file npm had also renumbered.

    Raises:
        ValueError: If the manifest does not declare exactly one version.
    """
    matches = _DASHBOARD_VERSION_PATTERN.findall(DASHBOARD_MANIFEST.read_text(encoding="utf-8"))
    if len(matches) != 1:
        raise ValueError(
            f"{DASHBOARD_MANIFEST} must declare exactly one top-level version; found {len(matches)}"
        )
    return str(matches[0])


def changelog_releases(text: str | None = None) -> tuple[Release, ...]:
    """Return every dated release the changelog records, newest first."""
    document = CHANGELOG.read_text(encoding="utf-8") if text is None else text
    return tuple(
        Release(version=match["version"], date=match["date"])
        for match in _RELEASE_HEADING.finditer(document)
    )


def version_from_tag(tag: str) -> str:
    """Return the version a ``vX.Y.Z`` tag names.

    Raises:
        ValueError: If the tag is not of that shape.
    """
    if not tag.startswith("v"):
        raise ValueError(f"a release tag must start with 'v'; got {tag!r}")
    version = tag[1:]
    if not _SEMVER.fullmatch(version):
        raise ValueError(f"a release tag must be vMAJOR.MINOR.PATCH; got {tag!r}")
    return version


def problems(tag: str | None = None) -> tuple[str, ...]:
    """Return every inconsistency between the version's several statements.

    An empty tuple is the only passing answer. Every problem names the file that
    has to change, because the caller is a person about to cut a release and the
    useful output is an edit, not a verdict.

    Args:
        tag: The release tag, when one is being cut. Without it the version is
            only checked for internal consistency, which is what the test suite
            needs on every branch.
    """
    found: list[str] = []
    version = declared_version()

    if not _SEMVER.fullmatch(version):
        found.append(f"{VERSION_FILE.name}: __version__ {version!r} is not MAJOR.MINOR.PATCH")

    dashboard = dashboard_version()
    if dashboard != version:
        found.append(
            f"web/package.json: version {dashboard!r} does not match __version__ {version!r}"
        )

    releases = changelog_releases()
    if not releases:
        found.append("CHANGELOG.md: no dated release section found")
    elif releases[0].version != version:
        found.append(
            f"CHANGELOG.md: newest release is {releases[0].version!r}, "
            f"but __version__ is {version!r}"
        )

    duplicated = _duplicates(release.version for release in releases)
    found.extend(f"CHANGELOG.md: {name} is recorded more than once" for name in duplicated)

    found.extend(
        f"{name} is missing from the repository root"
        for name in REQUIRED_FILES
        if not (REPOSITORY_ROOT / name).is_file()
    )

    if tag is not None:
        try:
            tagged = version_from_tag(tag)
        except ValueError as error:
            found.append(str(error))
        else:
            if tagged != version:
                found.append(f"tag {tag!r} does not match __version__ {version!r}")

    return tuple(found)


def _duplicates(values: Iterable[str]) -> tuple[str, ...]:
    """Return the values that appear more than once, in order of first sight."""
    seen: set[str] = set()
    repeated: list[str] = []
    for value in values:
        if value in seen and value not in repeated:
            repeated.append(value)
        seen.add(value)
    return tuple(repeated)


def draft_changelog(since: str | None = None) -> str:
    """Return a changelog section drafted from the commits since ``since``.

    A *draft*, and deliberately not a generated changelog. Commit subjects
    describe what an author did; a changelog describes what a reader gets, and
    the two differ often enough that generating one from the other produces a
    document nobody reads twice. This prints the raw material under the headings
    an editor then fills in - which is the same reason ``docs/progress.md`` is
    written rather than derived ([ADR 0011](../docs/adr/0011-release-engineering.md)).

    Args:
        since: A git revision. Defaults to the most recent tag, or the root
            commit when the repository has no tags.
    """
    start = since if since is not None else _latest_tag()
    span = f"{start}..HEAD" if start else "HEAD"
    subjects = _git("log", "--no-merges", "--format=%s", span)
    lines = [line for line in subjects.splitlines() if line.strip()]
    body = "\n".join(f"- {line}" for line in lines) or "- (no commits)"
    return (
        f"## [Unreleased]\n\n"
        f"Drafted from `git log {span}`. Rewrite each line as a change a reader\n"
        f"receives, then move it under Added / Changed / Fixed / Removed.\n\n"
        f"{body}\n"
    )


def _latest_tag() -> str:
    """Return the most recent tag, or an empty string when there is none."""
    try:
        return _git("describe", "--tags", "--abbrev=0").strip()
    except subprocess.CalledProcessError:
        return ""


def _git(*arguments: str) -> str:
    """Return the standard output of a git command run at the repository root.

    Raises:
        CalledProcessError: If git exits non-zero.
    """
    completed = subprocess.run(  # noqa: S603 - fixed argv, no shell
        ["git", *arguments],  # noqa: S607 - git is resolved from PATH by design
        capture_output=True,
        check=True,
        cwd=REPOSITORY_ROOT,
        text=True,
    )
    return completed.stdout


def main(argv: list[str] | None = None) -> int:
    """Run a release command. Returns the process exit code."""
    parser = argparse.ArgumentParser(prog="tools.release", description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)

    check = commands.add_parser("check", help="verify every statement of the version agrees")
    check.add_argument("--tag", default=None, help="the release tag being cut, e.g. v1.0.0")

    changelog = commands.add_parser("changelog", help="draft an Unreleased section from git log")
    changelog.add_argument(
        "--since", default=None, help="revision to start from (default: last tag)"
    )

    commands.add_parser("version", help="print the declared version")

    options = parser.parse_args(argv)

    if options.command == "version":
        sys.stdout.write(f"{declared_version()}\n")
        return 0
    if options.command == "changelog":
        sys.stdout.write(draft_changelog(options.since))
        return 0

    # A malformed version file or manifest raises rather than answering, and a
    # traceback is the wrong output for somebody mid-release: the useful thing
    # is the same one-line error every other problem produces.
    try:
        found = problems(options.tag)
    except (OSError, ValueError) as error:
        sys.stderr.write(f"error: {error}\n")
        return 1
    if not found:
        sys.stdout.write(f"release metadata is consistent at {declared_version()}\n")
        return 0
    for problem in found:
        sys.stderr.write(f"error: {problem}\n")
    return 1


if __name__ == "__main__":  # pragma: no cover - process entry point
    raise SystemExit(main())
