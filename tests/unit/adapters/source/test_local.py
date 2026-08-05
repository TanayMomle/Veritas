"""What the local provider reads, and what it refuses to.

The refusals carry as much weight as the reads: a provider that followed a
symlink out of the tree, or accepted a ``..`` in a path, would let an analysis
index files the repository does not contain and cite them in a report.
"""

from __future__ import annotations

import sys
from pathlib import Path, PurePosixPath

import pytest

from veritas.adapters.source import WORKTREE, LocalSourceProvider
from veritas.shared.errors import DomainValidationError, SourceUnavailableError


def build(root: Path, files: dict[str, str]) -> LocalSourceProvider:
    """Write ``files`` under ``root`` and return a provider over it."""
    for name, content in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return LocalSourceProvider(root)


class TestConstruction:
    def test_it_names_itself_after_the_directory(self, tmp_path):
        root = tmp_path / "widgets"
        root.mkdir()
        assert LocalSourceProvider(root).identifier == "widgets"

    def test_an_explicit_identifier_wins(self, tmp_path):
        assert LocalSourceProvider(tmp_path, identifier="acme/widgets").identifier == "acme/widgets"

    def test_a_missing_directory_is_refused(self, tmp_path):
        with pytest.raises(SourceUnavailableError):
            LocalSourceProvider(tmp_path / "absent")

    def test_a_file_is_not_a_repository(self, tmp_path):
        target = tmp_path / "client.py"
        target.write_text("", encoding="utf-8")
        with pytest.raises(SourceUnavailableError):
            LocalSourceProvider(target)


class TestListing:
    def test_it_returns_repository_relative_posix_paths_in_order(self, tmp_path):
        provider = build(tmp_path, {"src/b.py": "", "src/a.py": "", "README.md": ""})
        assert provider.list_files(WORKTREE) == (
            PurePosixPath("README.md"),
            PurePosixPath("src/a.py"),
            PurePosixPath("src/b.py"),
        )

    def test_it_never_descends_a_directory_of_other_people_s_code(self, tmp_path):
        provider = build(
            tmp_path,
            {
                "src/a.py": "",
                ".git/config": "",
                "__pycache__/a.pyc": "",
                ".venv/lib/thing.py": "",
                "node_modules/pkg/index.py": "",
            },
        )
        assert provider.list_files(WORKTREE) == (PurePosixPath("src/a.py"),)

    def test_exclusions_are_configurable(self, tmp_path):
        build(tmp_path, {"src/a.py": "", "vendor/b.py": ""})
        provider = LocalSourceProvider(tmp_path, excluded_directories=frozenset({"vendor"}))
        assert provider.list_files(WORKTREE) == (PurePosixPath("src/a.py"),)

    def test_prefixes_restrict_the_listing(self, tmp_path):
        provider = build(tmp_path, {"src/a.py": "", "docs/b.md": ""})
        assert provider.list_files(WORKTREE, ["src"]) == (PurePosixPath("src/a.py"),)

    def test_an_unreadable_directory_contributes_nothing(self, tmp_path, monkeypatch):
        provider = build(tmp_path, {"src/a.py": ""})

        def refuse(_self):
            raise PermissionError("nope")

        monkeypatch.setattr(Path, "iterdir", refuse)
        assert provider.list_files(WORKTREE) == ()

    @pytest.mark.skipif(sys.platform == "win32", reason="symlinks need a privilege on Windows")
    def test_symlinks_are_neither_read_nor_followed(self, tmp_path):
        outside = tmp_path / "outside"
        outside.mkdir()
        (outside / "secret.py").write_text("SECRET = 1", encoding="utf-8")
        root = tmp_path / "repo"
        provider = build(root, {"src/a.py": ""})
        (root / "link.py").symlink_to(outside / "secret.py")
        (root / "linked").symlink_to(outside, target_is_directory=True)

        assert provider.list_files(WORKTREE) == (PurePosixPath("src/a.py"),)


class TestReading:
    def test_it_returns_the_contents(self, tmp_path):
        provider = build(tmp_path, {"src/a.py": "VALUE = 1\n"})
        assert provider.read_text(PurePosixPath("src/a.py"), WORKTREE) == "VALUE = 1\n"

    def test_a_missing_file_is_not_an_error(self, tmp_path):
        provider = build(tmp_path, {})
        assert provider.read_text(PurePosixPath("src/absent.py"), WORKTREE) is None

    def test_a_directory_is_not_a_file(self, tmp_path):
        provider = build(tmp_path, {"src/a.py": ""})
        assert provider.read_text(PurePosixPath("src"), WORKTREE) is None

    def test_undecodable_contents_are_reported(self, tmp_path):
        (tmp_path / "blob.py").write_bytes(b"\xff\xfe\x00binary")
        provider = LocalSourceProvider(tmp_path)
        with pytest.raises(SourceUnavailableError):
            provider.read_text(PurePosixPath("blob.py"), WORKTREE)

    def test_a_traversing_path_never_reaches_the_filesystem(self, tmp_path):
        # Canonicalisation refuses it before the root check does. Both guards
        # exist: this one catches `..`, the root check catches a symlink.
        provider = build(tmp_path, {})
        with pytest.raises(DomainValidationError):
            provider.read_text(PurePosixPath("../../etc/passwd"), WORKTREE)

    @pytest.mark.skipif(sys.platform == "win32", reason="symlinks need a privilege on Windows")
    def test_a_path_that_leaves_the_repository_through_a_link_is_refused(self, tmp_path):
        outside = tmp_path / "outside"
        outside.mkdir()
        (outside / "secret.py").write_text("SECRET = 1", encoding="utf-8")
        root = tmp_path / "repo"
        provider = build(root, {"src/a.py": ""})
        (root / "linked").symlink_to(outside, target_is_directory=True)

        with pytest.raises(SourceUnavailableError):
            provider.read_text(PurePosixPath("linked/secret.py"), WORKTREE)

    def test_an_unreadable_file_is_reported(self, tmp_path, monkeypatch):
        provider = build(tmp_path, {"src/a.py": ""})

        def refuse(_self, **_kwargs):
            raise PermissionError(13, "Permission denied")

        monkeypatch.setattr(Path, "read_text", refuse)
        with pytest.raises(SourceUnavailableError):
            provider.read_text(PurePosixPath("src/a.py"), WORKTREE)


class TestRevisions:
    def test_only_the_working_tree_can_be_listed(self, tmp_path):
        provider = build(tmp_path, {})
        with pytest.raises(SourceUnavailableError):
            provider.list_files("main")

    def test_only_the_working_tree_can_be_read(self, tmp_path):
        provider = build(tmp_path, {"src/a.py": ""})
        with pytest.raises(SourceUnavailableError):
            provider.read_text(PurePosixPath("src/a.py"), "HEAD~1")

    def test_two_revisions_cannot_be_compared(self, tmp_path):
        provider = build(tmp_path, {})
        with pytest.raises(SourceUnavailableError):
            provider.changed_paths("base", "head")
