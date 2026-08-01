"""Path handling is a security boundary: paths arrive from untrusted diffs."""

from __future__ import annotations

from pathlib import Path, PurePosixPath

import pytest

from veritas.shared.errors import DomainValidationError
from veritas.shared.paths import is_within, normalize_repo_path, relative_to_root


class TestNormalizeRepoPath:
    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            ("src/client.py", "src/client.py"),
            ("src\\client.py", "src/client.py"),
            ("./src/./client.py", "src/client.py"),
            ("  docs/api.md  ", "docs/api.md"),
            ("README.md", "README.md"),
        ],
    )
    def test_canonicalises_equivalent_spellings(self, raw, expected):
        assert normalize_repo_path(raw) == PurePosixPath(expected)

    @pytest.mark.parametrize(
        "raw",
        [
            "",
            "   ",
            "/etc/passwd",
            "C:\\Windows\\System32\\config",
            "../../.ssh/id_rsa",
            "src/../../secrets",
            ".",
            "./",
        ],
    )
    def test_rejects_absolute_and_traversing_paths(self, raw):
        with pytest.raises(DomainValidationError):
            normalize_repo_path(raw)

    def test_accepts_a_pathlib_input(self):
        assert normalize_repo_path(PurePosixPath("src/client.py")) == PurePosixPath("src/client.py")


class TestIsWithin:
    def test_accepts_a_child(self, tmp_path: Path):
        child = tmp_path / "src" / "client.py"
        child.parent.mkdir(parents=True)
        child.write_text("x", encoding="utf-8")
        assert is_within(tmp_path, child)

    def test_accepts_the_root_itself(self, tmp_path: Path):
        assert is_within(tmp_path, tmp_path)

    def test_rejects_a_sibling(self, tmp_path: Path):
        root = tmp_path / "repo"
        root.mkdir()
        assert not is_within(root, tmp_path / "elsewhere" / "file.txt")

    def test_rejects_a_traversing_path(self, tmp_path: Path):
        root = tmp_path / "repo"
        root.mkdir()
        assert not is_within(root, root / ".." / "escaped.txt")

    def test_treats_an_unresolvable_path_as_outside(self, tmp_path: Path, monkeypatch):
        # Resolution can fail on a malformed or too-deep path. Failing closed is
        # the only safe answer for a containment check.
        def explode(*_args: object, **_kwargs: object) -> Path:
            raise OSError("cannot resolve")

        monkeypatch.setattr(Path, "resolve", explode)
        assert not is_within(tmp_path, tmp_path / "child")


class TestRelativeToRoot:
    def test_returns_a_repository_relative_path(self, tmp_path: Path):
        child = tmp_path / "src" / "client.py"
        child.parent.mkdir(parents=True)
        child.write_text("x", encoding="utf-8")
        assert relative_to_root(tmp_path, child) == PurePosixPath("src/client.py")

    def test_rejects_a_path_outside_the_root(self, tmp_path: Path):
        root = tmp_path / "repo"
        root.mkdir()
        with pytest.raises(DomainValidationError):
            relative_to_root(root, tmp_path / "outside.txt")
