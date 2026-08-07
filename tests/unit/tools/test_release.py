"""The release checks, checked.

A consistency check that is itself wrong is worse than none: it reports green
over a mismatch. So each rule is exercised against text that violates it, not
only against the repository, which passes today and would pass with the checks
deleted.
"""

from __future__ import annotations

import pytest

from tools import release


class TestDeclaredVersion:
    def test_reads_the_one_authoritative_version(self):
        assert release.declared_version() == release.dashboard_version()

    def test_rejects_a_file_declaring_none(self, monkeypatch, tmp_path):
        empty = tmp_path / "__init__.py"
        empty.write_text('"""No version here."""\n', encoding="utf-8")
        monkeypatch.setattr(release, "VERSION_FILE", empty)
        with pytest.raises(ValueError, match="exactly one __version__"):
            release.declared_version()

    def test_rejects_a_file_declaring_two(self, monkeypatch, tmp_path):
        doubled = tmp_path / "__init__.py"
        doubled.write_text('__version__ = "1.0.0"\n__version__ = "2.0.0"\n', encoding="utf-8")
        monkeypatch.setattr(release, "VERSION_FILE", doubled)
        with pytest.raises(ValueError, match="exactly one __version__"):
            release.declared_version()


class TestDashboardVersion:
    def test_rejects_a_manifest_declaring_none(self, monkeypatch, tmp_path):
        manifest = tmp_path / "package.json"
        manifest.write_text('{\n  "name": "veritas-dashboard"\n}\n', encoding="utf-8")
        monkeypatch.setattr(release, "DASHBOARD_MANIFEST", manifest)
        with pytest.raises(ValueError, match="exactly one top-level version"):
            release.dashboard_version()

    def test_ignores_a_nested_version(self, monkeypatch, tmp_path):
        manifest = tmp_path / "package.json"
        manifest.write_text(
            '{\n  "version": "1.0.0",\n  "dependencies": {\n    "version": "9.9.9"\n  }\n}\n',
            encoding="utf-8",
        )
        monkeypatch.setattr(release, "DASHBOARD_MANIFEST", manifest)
        assert release.dashboard_version() == "1.0.0"


class TestChangelogReleases:
    def test_reads_dated_sections_newest_first(self):
        document = (
            "# Changelog\n\n"
            "## [Unreleased]\n\n"
            "## [1.0.0] - 2026-08-07\n\nthings\n\n"
            "## [0.1.0] - 2026-01-01\n\nolder things\n"
        )
        releases = release.changelog_releases(document)
        assert [entry.version for entry in releases] == ["1.0.0", "0.1.0"]
        assert releases[0].date == "2026-08-07"

    def test_ignores_an_undated_heading(self):
        assert release.changelog_releases("## [Unreleased]\n") == ()


class TestVersionFromTag:
    def test_reads_a_release_tag(self):
        assert release.version_from_tag("v1.2.3") == "1.2.3"

    @pytest.mark.parametrize("tag", ["1.2.3", "release-1.2.3", "v1.2", "v1.2.3.4", "v1.2.3rc1"])
    def test_rejects_anything_else(self, tag):
        with pytest.raises(ValueError, match="release tag"):
            release.version_from_tag(tag)


class TestProblems:
    def test_the_repository_is_consistent(self):
        assert release.problems() == ()

    def test_the_repository_is_consistent_with_its_own_tag(self):
        assert release.problems(f"v{release.declared_version()}") == ()

    def test_reports_a_tag_that_does_not_match(self):
        found = release.problems("v99.0.0")
        assert any("does not match __version__" in problem for problem in found)

    def test_reports_a_malformed_tag(self):
        found = release.problems("1.0.0")
        assert any("must start with 'v'" in problem for problem in found)

    def test_reports_a_dashboard_that_drifted(self, monkeypatch, tmp_path):
        manifest = tmp_path / "package.json"
        manifest.write_text('{\n  "version": "0.9.0",\n}\n', encoding="utf-8")
        monkeypatch.setattr(release, "DASHBOARD_MANIFEST", manifest)
        found = release.problems()
        assert any("web/package.json" in problem for problem in found)

    def test_reports_a_changelog_that_has_not_been_updated(self, monkeypatch, tmp_path):
        changelog = tmp_path / "CHANGELOG.md"
        changelog.write_text("# Changelog\n\n## [0.1.0] - 2026-01-01\n", encoding="utf-8")
        monkeypatch.setattr(release, "CHANGELOG", changelog)
        found = release.problems()
        assert any("newest release is" in problem for problem in found)

    def test_reports_an_empty_changelog(self, monkeypatch, tmp_path):
        changelog = tmp_path / "CHANGELOG.md"
        changelog.write_text("# Changelog\n", encoding="utf-8")
        monkeypatch.setattr(release, "CHANGELOG", changelog)
        found = release.problems()
        assert any("no dated release section" in problem for problem in found)

    def test_reports_a_version_recorded_twice(self, monkeypatch, tmp_path):
        changelog = tmp_path / "CHANGELOG.md"
        version = release.declared_version()
        changelog.write_text(
            f"# Changelog\n\n## [{version}] - 2026-08-07\n\n## [{version}] - 2026-08-01\n",
            encoding="utf-8",
        )
        monkeypatch.setattr(release, "CHANGELOG", changelog)
        found = release.problems()
        assert any("recorded more than once" in problem for problem in found)

    def test_reports_a_missing_community_file(self, monkeypatch, tmp_path):
        monkeypatch.setattr(release, "REPOSITORY_ROOT", tmp_path)
        found = release.problems()
        assert any("SECURITY.md is missing" in problem for problem in found)


class TestMain:
    def test_check_passes_over_the_repository(self, capsys):
        assert release.main(["check"]) == 0
        assert "consistent" in capsys.readouterr().out

    def test_check_fails_on_a_mismatched_tag(self, capsys):
        assert release.main(["check", "--tag", "v99.0.0"]) == 1
        assert "error:" in capsys.readouterr().err

    def test_check_reports_a_malformed_manifest_without_a_traceback(
        self, capsys, monkeypatch, tmp_path
    ):
        manifest = tmp_path / "package.json"
        manifest.write_text('{\n  "name": "veritas-dashboard"\n}\n', encoding="utf-8")
        monkeypatch.setattr(release, "DASHBOARD_MANIFEST", manifest)
        assert release.main(["check"]) == 1
        assert "exactly one top-level version" in capsys.readouterr().err

    def test_version_prints_the_declared_version(self, capsys):
        assert release.main(["version"]) == 0
        assert capsys.readouterr().out.strip() == release.declared_version()

    def test_changelog_drafts_from_git(self, capsys):
        assert release.main(["changelog", "--since", "HEAD~1"]) == 0
        drafted = capsys.readouterr().out
        assert drafted.startswith("## [Unreleased]")
        assert "HEAD~1..HEAD" in drafted


class TestFormattedPaths:
    """The format gate is scoped, and the scope must not drift.

    Phases 0-7 predate formatter adoption (docs/progress.md, debt 24), so
    `ruff format --check` runs over Phase 8 paths only. Three files would
    otherwise each carry their own copy of that list.
    """

    def test_every_formatted_path_exists(self):
        for path in release.FORMATTED_PATHS:
            assert (release.REPOSITORY_ROOT / path).is_dir(), path

    def test_ci_formats_exactly_those_paths(self):
        workflow = (release.REPOSITORY_ROOT / ".github/workflows/ci.yml").read_text(
            encoding="utf-8"
        )
        expected = "ruff format --check " + " ".join(release.FORMATTED_PATHS)
        assert expected in workflow

    def test_pre_commit_formats_exactly_those_paths(self):
        configuration = (release.REPOSITORY_ROOT / ".pre-commit-config.yaml").read_text(
            encoding="utf-8"
        )
        for path in release.FORMATTED_PATHS:
            assert f"^{path}/" in configuration
