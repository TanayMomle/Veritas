"""The provider that finally lets the engine see two revisions.

Every assertion runs against a repository git actually built. The point of the
adapter is being right about git's output, and a fixture that returned what the
parser expects would prove only that the fixture agrees with itself.
"""

from __future__ import annotations

import shutil
from pathlib import Path, PurePosixPath

import pytest

from tests.documents import build_pipeline
from tests.github import commit, git, init
from veritas.adapters.git import GitSourceProvider
from veritas.adapters.parsing import PythonAdapter
from veritas.analysis.code import LanguageRegistry, SymbolIndexer
from veritas.analysis.pipeline import AnalysisPipeline
from veritas.analysis.verification import DEFAULT_RULES, RuleRegistry, VerificationEngine
from veritas.core.models import ChangeKind
from veritas.shared.errors import SourceUnavailableError

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")

BEFORE = '''\
"""A client."""


def fetch(url, timeout=30):
    """Fetch a resource."""
    return url
'''

AFTER = '''\
"""A client."""


def fetch(url, timeout_s=30):
    """Fetch a resource."""
    return url
'''

GUIDE = """\
# Guide

Call `mypkg.client.fetch(url, timeout=30)` to read a resource.
"""


@pytest.fixture
def repository(tmp_path: Path) -> tuple[Path, str, str]:
    """Return a repository with a renamed parameter between two commits."""
    root = init(tmp_path / "repo")
    base = commit(root, {"src/mypkg/client.py": BEFORE, "docs/guide.md": GUIDE}, "before")
    head = commit(root, {"src/mypkg/client.py": AFTER}, "after")
    return root, base, head


class TestConstruction:
    def test_it_finds_the_root_from_a_subdirectory(self, repository):
        root, _, _ = repository
        with GitSourceProvider(root / "src" / "mypkg") as provider:
            assert provider.root == root.resolve()

    def test_the_identifier_defaults_to_the_directory_name(self, repository):
        root, _, _ = repository
        with GitSourceProvider(root) as provider:
            assert provider.identifier == "repo"

    def test_a_forge_can_supply_the_real_identity(self, repository):
        root, _, _ = repository
        with GitSourceProvider(root, identifier="acme/widgets") as provider:
            assert provider.identifier == "acme/widgets"

    def test_a_directory_that_is_not_a_repository_is_refused(self, tmp_path: Path):
        with pytest.raises(SourceUnavailableError):
            GitSourceProvider(tmp_path)

    def test_a_path_that_does_not_exist_is_refused(self, tmp_path: Path):
        with pytest.raises(SourceUnavailableError):
            GitSourceProvider(tmp_path / "absent")


class TestListFiles:
    def test_it_lists_what_the_revision_tracked(self, repository):
        root, base, _ = repository
        with GitSourceProvider(root) as provider:
            listed = provider.list_files(base)
        assert listed == (PurePosixPath("docs/guide.md"), PurePosixPath("src/mypkg/client.py"))

    def test_untracked_files_are_invisible(self, repository):
        root, _, head = repository
        (root / "scratch.py").write_text("SECRET = 1\n", encoding="utf-8")
        with GitSourceProvider(root) as provider:
            assert PurePosixPath("scratch.py") not in provider.list_files(head)

    def test_prefixes_restrict_the_listing(self, repository):
        root, _, head = repository
        with GitSourceProvider(root) as provider:
            assert provider.list_files(head, ["src"]) == (PurePosixPath("src/mypkg/client.py"),)

    def test_an_unknown_revision_is_refused(self, repository):
        root, _, _ = repository
        with GitSourceProvider(root) as provider, pytest.raises(SourceUnavailableError):
            provider.list_files("no-such-revision")

    def test_a_revision_that_is_really_an_option_is_refused(self, repository):
        root, _, _ = repository
        with GitSourceProvider(root) as provider, pytest.raises(SourceUnavailableError):
            provider.list_files("--upload-pack=evil")

    def test_a_path_with_a_newline_cannot_forge_a_second_entry(self, tmp_path: Path):
        """``-z`` exists for this; a line-based parser would see two files."""
        root = init(tmp_path / "repo")
        awkward = "odd\nname.py"
        try:
            (root / awkward).write_text("X = 1\n", encoding="utf-8")
        except OSError:
            pytest.skip("this filesystem does not allow a newline in a filename")
        commit(root, {})
        with GitSourceProvider(root) as provider:
            assert provider.list_files("HEAD") == (PurePosixPath(awkward),)


class TestReadText:
    def test_each_revision_sees_its_own_content(self, repository):
        root, base, head = repository
        with GitSourceProvider(root) as provider:
            path = PurePosixPath("src/mypkg/client.py")
            assert "timeout=30" in (provider.read_text(path, base) or "")
            assert "timeout_s=30" in (provider.read_text(path, head) or "")

    def test_a_file_absent_at_a_revision_returns_none(self, repository):
        root, base, _ = repository
        added = commit(root, {"src/mypkg/extra.py": "X = 1\n"}, "add")
        with GitSourceProvider(root) as provider:
            path = PurePosixPath("src/mypkg/extra.py")
            assert provider.read_text(path, base) is None
            assert provider.read_text(path, added) is not None

    def test_content_that_is_not_text_is_refused(self, tmp_path: Path):
        root = init(tmp_path / "repo")
        (root / "logo.bin").write_bytes(b"\xff\xfe\x00binary")
        commit(root, {})
        with GitSourceProvider(root) as provider, pytest.raises(SourceUnavailableError):
            provider.read_text(PurePosixPath("logo.bin"), "HEAD")

    def test_a_path_escaping_the_repository_is_refused(self, repository):
        root, _, head = repository
        with GitSourceProvider(root) as provider, pytest.raises(SourceUnavailableError):
            provider.read_text(PurePosixPath("../../../etc/passwd"), head)


class TestChangedPaths:
    def test_it_reports_a_modification(self, repository):
        root, base, head = repository
        with GitSourceProvider(root) as provider:
            assert provider.changed_paths(base, head) == (PurePosixPath("src/mypkg/client.py"),)

    def test_it_reports_an_addition_and_a_deletion(self, repository):
        root, _, head = repository
        after = commit(root, {"docs/guide.md": None, "docs/new.md": "# New\n"}, "shuffle")
        with GitSourceProvider(root) as provider:
            assert provider.changed_paths(head, after) == (
                PurePosixPath("docs/guide.md"),
                PurePosixPath("docs/new.md"),
            )

    def test_a_rename_reports_both_halves(self, repository):
        """A comment may need the new path; a symbol left the old one."""
        root, _, head = repository
        git(root, "mv", "docs/guide.md", "docs/manual.md")
        after = commit(root, {}, "rename")
        with GitSourceProvider(root) as provider:
            assert provider.changed_paths(head, after) == (
                PurePosixPath("docs/guide.md"),
                PurePosixPath("docs/manual.md"),
            )

    def test_identical_revisions_changed_nothing(self, repository):
        root, _, head = repository
        with GitSourceProvider(root) as provider:
            assert provider.changed_paths(head, head) == ()

    def test_an_unknown_revision_is_refused(self, repository):
        root, _, head = repository
        with GitSourceProvider(root) as provider, pytest.raises(SourceUnavailableError):
            provider.changed_paths("no-such-revision", head)


class TestChangedLines:
    """What `changed_paths` cannot say, and a review comment needs.

    A forge accepts an inline comment only on a line inside a hunk, and rejects
    the whole review over one that is not. Knowing the file was touched is
    therefore necessary and not sufficient.
    """

    def test_it_reports_the_head_lines_a_modification_produced(self, repository):
        root, base, head = repository
        with GitSourceProvider(root) as provider:
            lines = provider.changed_lines(base, head)
        assert set(lines) == {PurePosixPath("src/mypkg/client.py")}
        assert lines[PurePosixPath("src/mypkg/client.py")] == frozenset({4})

    def test_an_addition_reports_every_line_of_the_new_file(self, repository):
        root, _, head = repository
        after = commit(root, {"docs/new.md": "# New\n\nTwo lines.\n"}, "add")
        with GitSourceProvider(root) as provider:
            lines = provider.changed_lines(head, after)
        assert lines[PurePosixPath("docs/new.md")] == frozenset({1, 2, 3})

    def test_a_deletion_contributes_no_line(self, repository):
        """There is no line at head to attach anything to."""
        root, _, head = repository
        after = commit(root, {"docs/guide.md": None}, "delete")
        with GitSourceProvider(root) as provider:
            assert PurePosixPath("docs/guide.md") not in provider.changed_lines(head, after)

    def test_an_edit_far_from_a_claim_reports_only_the_edited_lines(self, repository):
        """The case that makes file-level bounding wrong."""
        root, _, head = repository
        guide = (root / "docs" / "guide.md").read_text(encoding="utf-8")
        after = commit(root, {"docs/guide.md": f"{guide}\nAppended.\n"}, "append")
        with GitSourceProvider(root) as provider:
            lines = provider.changed_lines(head, after)
        touched = lines[PurePosixPath("docs/guide.md")]
        assert min(touched) > 3, "the first paragraph was not edited"

    def test_several_hunks_in_one_file_are_all_reported(self, tmp_path: Path):
        root = init(tmp_path / "repo")
        original = "\n".join(f"line {index}" for index in range(1, 21)) + "\n"
        base = commit(root, {"notes.txt": original}, "before")
        edited = original.replace("line 2\n", "LINE 2\n").replace("line 18\n", "LINE 18\n")
        head = commit(root, {"notes.txt": edited}, "after")
        with GitSourceProvider(root) as provider:
            assert provider.changed_lines(base, head)[PurePosixPath("notes.txt")] == frozenset(
                {2, 18}
            )

    def test_a_binary_file_contributes_no_line(self, tmp_path: Path):
        root = init(tmp_path / "repo")
        (root / "logo.bin").write_bytes(b"\x00\x01")
        base = commit(root, {}, "before")
        (root / "logo.bin").write_bytes(b"\x00\x02")
        head = commit(root, {}, "after")
        with GitSourceProvider(root) as provider:
            assert provider.changed_lines(base, head) == {}

    def test_identical_revisions_changed_nothing(self, repository):
        root, _, head = repository
        with GitSourceProvider(root) as provider:
            assert provider.changed_lines(head, head) == {}

    def test_an_unknown_revision_is_refused(self, repository):
        root, _, head = repository
        with GitSourceProvider(root) as provider, pytest.raises(SourceUnavailableError):
            provider.changed_lines("no-such-revision", head)

    def test_a_non_ascii_path_is_reported_as_itself(self, tmp_path: Path):
        """`core.quotePath=false`; otherwise the name arrives C-escaped."""
        root = init(tmp_path / "repo")
        base = commit(root, {"README.md": "# Guide\n"}, "before")
        head = commit(root, {"café.md": "# Café\n"}, "after")
        with GitSourceProvider(root) as provider:
            assert PurePosixPath("café.md") in provider.changed_lines(base, head)


class TestTheWholeEngineOverRealRevisions:
    """Step three of phase 5: the claim the whole phase exists to make."""

    def test_a_renamed_parameter_becomes_a_break_that_names_the_edit(self, repository):
        root, base, head = repository
        pipeline = AnalysisPipeline(
            indexer=SymbolIndexer(LanguageRegistry.of(PythonAdapter())),
            claims=build_pipeline(),
            engine=VerificationEngine(registry=RuleRegistry.of(*DEFAULT_RULES)),
        )
        with GitSourceProvider(root, identifier="acme/widgets") as provider:
            outcome = pipeline.run(provider, head, base_revision=base)

        broken = outcome.report.broken
        assert broken, "the documented timeout parameter no longer exists"
        assert outcome.report.target.base_revision == base
        assert any(
            change.kind is ChangeKind.PARAMETER_RENAMED
            for finding in broken
            for change in finding.changes
        )

    def test_the_same_repository_without_a_base_explains_nothing(self, repository):
        root, _, head = repository
        pipeline = AnalysisPipeline(
            indexer=SymbolIndexer(LanguageRegistry.of(PythonAdapter())),
            claims=build_pipeline(),
            engine=VerificationEngine(registry=RuleRegistry.of(*DEFAULT_RULES)),
        )
        with GitSourceProvider(root) as provider:
            outcome = pipeline.run(provider, head)
        assert all(finding.changes == () for finding in outcome.report.broken)
