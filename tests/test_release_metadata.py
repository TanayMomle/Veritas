"""What a released repository must be able to say about itself.

Every assertion here is a claim a reader can check in thirty seconds and a build
can check in one: that the version is stated once, that the files a released
project is expected to carry exist, that the documentation's links point at
files, and that the packaging metadata matches what is actually shipped.

None of it tests Veritas' behaviour. It tests the release, which is the artefact
phase 8 exists to produce.
"""

from __future__ import annotations

import re
import tomllib
from importlib.metadata import version as installed_version
from pathlib import Path

import pytest

import veritas
from tools import release

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"

#: Markdown inline links, which is the only link form this repository uses.
_LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")

#: The Markdown files whose links are checked: everything a reader reaches from
#: the README, and the README itself.
_DOCUMENTS = sorted(
    [*ROOT.glob("*.md"), *DOCS.rglob("*.md"), *(ROOT / "examples").rglob("*.md")]
)


def pyproject() -> dict[str, object]:
    return tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))


class TestVersion:
    def test_one_version_is_authoritative(self):
        assert veritas.__version__ == release.declared_version()

    def test_the_installed_distribution_agrees(self):
        assert installed_version("veritas") == veritas.__version__

    def test_pyproject_does_not_restate_it(self):
        project = pyproject()["project"]
        assert isinstance(project, dict)
        assert "version" not in project, "the version is read from veritas.__init__ by hatchling"
        assert project["dynamic"] == ["version"]

    def test_every_statement_of_the_version_agrees(self):
        assert release.problems() == ()


class TestRequiredFiles:
    @pytest.mark.parametrize("name", release.REQUIRED_FILES)
    def test_exists_and_says_something(self, name):
        path = ROOT / name
        assert path.is_file(), f"{name} is missing"
        assert len(path.read_text(encoding="utf-8").strip()) > 200, f"{name} is a stub"

    def test_the_licence_is_the_one_the_metadata_claims(self):
        licence = (ROOT / "LICENSE").read_text(encoding="utf-8")
        assert "MIT License" in licence
        classifiers = pyproject()["project"]["classifiers"]  # type: ignore[index]
        assert "License :: OSI Approved :: MIT License" in classifiers


class TestPackaging:
    def test_the_package_ships_its_type_marker(self):
        assert (ROOT / "src" / "veritas" / "py.typed").is_file()

    def test_the_maturity_classifier_matches_the_version(self):
        classifiers = pyproject()["project"]["classifiers"]  # type: ignore[index]
        major = int(veritas.__version__.split(".")[0])
        if major >= 1:
            assert "Development Status :: 5 - Production/Stable" in classifiers
        assert "Development Status :: 3 - Alpha" not in classifiers

    def test_every_sdist_path_exists(self):
        build = pyproject()["tool"]["hatch"]["build"]  # type: ignore[index]
        for entry in build["targets"]["sdist"]["include"]:
            assert (ROOT / entry.lstrip("/")).exists(), entry

    def test_the_benchmark_tooling_is_outside_the_product(self):
        """Release tooling must not be importable from the installed package."""
        assert not (ROOT / "src" / "veritas" / "benchmark").exists()
        wheel = pyproject()["tool"]["hatch"]["build"]["targets"]["wheel"]  # type: ignore[index]
        assert wheel["packages"] == ["src/veritas"]


class TestDocumentationLinks:
    @pytest.mark.parametrize("document", _DOCUMENTS, ids=lambda path: str(path.name))
    def test_every_relative_link_resolves(self, document: Path):
        broken = [
            target
            for target in _LINK.findall(document.read_text(encoding="utf-8"))
            if _is_relative(target) and not (document.parent / _without_fragment(target)).exists()
        ]
        assert not broken, f"{document.relative_to(ROOT)} links to {broken}"

    @pytest.mark.parametrize("document", _DOCUMENTS, ids=lambda path: str(path.name))
    def test_every_section_link_names_a_real_heading(self, document: Path):
        """Deep links into the debt register are the ones that rot first.

        Sixty-odd links point at a numbered entry in `docs/progress.md`, and
        renaming an entry breaks every one of them silently. This is the same
        failure Veritas exists to detect, one level up: documentation asserting
        something about a document that is no longer true.
        """
        broken: list[str] = []
        for target in _LINK.findall(document.read_text(encoding="utf-8")):
            if not _is_relative(target) or "#" not in target:
                continue
            path, fragment = target.split("#", 1)
            destination = (document.parent / path).resolve() if path else document.resolve()
            if destination.suffix != ".md" or not destination.is_file():
                continue
            if fragment not in _headings(destination):
                broken.append(target)
        assert not broken, f"{document.relative_to(ROOT)} links to missing sections {broken}"


class TestDecisionRecords:
    def test_the_index_lists_every_record(self):
        index = (DOCS / "adr" / "README.md").read_text(encoding="utf-8")
        for record in sorted((DOCS / "adr").glob("0*.md")):
            assert record.name in index, f"{record.name} is not in the ADR index"

    def test_every_indexed_record_exists(self):
        index = (DOCS / "adr" / "README.md").read_text(encoding="utf-8")
        for name in re.findall(r"\((0\d{3}-[a-z0-9-]+\.md)\)", index):
            assert (DOCS / "adr" / name).is_file(), name


class TestCompatibility:
    def test_the_matrix_covers_every_supported_python(self):
        matrix = (DOCS / "compatibility.md").read_text(encoding="utf-8")
        classifiers = pyproject()["project"]["classifiers"]  # type: ignore[index]
        for classifier in classifiers:
            if classifier.startswith("Programming Language :: Python :: 3."):
                supported = classifier.rsplit(" :: ", 1)[1]
                assert supported in matrix, f"Python {supported} is not in the matrix"

    def test_the_matrix_names_every_install_extra(self):
        matrix = (DOCS / "compatibility.md").read_text(encoding="utf-8")
        extras = pyproject()["project"]["optional-dependencies"]  # type: ignore[index]
        for extra in extras:
            assert f"`{extra}`" in matrix, f"the {extra} extra is not in the matrix"


def _headings(document: Path) -> set[str]:
    """Return the anchors a Markdown file offers, as GitHub derives them.

    Lower-cased, formatting characters dropped, remaining punctuation removed,
    every space replaced by a hyphen — so an em dash surrounded by spaces leaves
    the double hyphen the links in this repository rely on.
    """
    anchors: set[str] = set()
    for heading in re.findall(r"^#{1,6}\s+(.*)$", document.read_text(encoding="utf-8"), re.M):
        text = re.sub(r"[`*~]", "", heading.strip().lower())
        anchors.add(re.sub(r"\s", "-", re.sub(r"[^\w\s-]", "", text).strip()))
    return anchors


def _is_relative(target: str) -> bool:
    """Return whether a link target is a path in this repository."""
    return not target.startswith(("http://", "https://", "mailto:", "#"))


def _without_fragment(target: str) -> str:
    """Return the path part of a link target."""
    return target.split("#", 1)[0] or "."
