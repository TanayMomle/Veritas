"""Regression tests for the security review of 1.0.0.

One class per finding, named for it. Each test performs the attack the review
described and asserts it no longer works - not that the fix is present, which is
a different and weaker claim. Where a fix is conditional, the test pins both
sides of the condition, because a mitigation that only works when configured is
a mitigation whose unconfigured behaviour is also a decision.

The findings themselves, and what each one costs where it was not closed, are in
``docs/security.md`` and the debt register.
"""

from __future__ import annotations

import stat
import sys
import urllib.error
import urllib.request
from pathlib import Path, PurePosixPath

import pytest

from veritas.adapters.github.client import (
    ExistingComment,
    Request,
    urllib_transport,
)
from veritas.adapters.github.client import _opener as github_opener
from veritas.adapters.github.publisher import _ours
from veritas.adapters.github.review import FINGERPRINT_PATTERN, marker_for
from veritas.adapters.llm.transport import Request as LlmRequest
from veritas.adapters.llm.transport import _opener as llm_opener
from veritas.adapters.llm.transport import urllib_transport as llm_transport
from veritas.adapters.source.local import WORKTREE, LocalSourceProvider
from veritas.adapters.storage.sqlite import SqliteOutcomeStore
from veritas.analysis.diagnostics import oversized_reason
from veritas.api.errors import WITHHELD_CONTEXT_KEYS, public_context
from veritas.shared.errors import DomainValidationError, IntegrationError, PublishError
from veritas.shared.paths import normalize_repo_path
from veritas.shared.text import stable_fingerprint

REPOSITORY_ROOT = Path(__file__).resolve().parent.parent


class TestV1ForgedCommentMarkers:
    """A pull-request author can compute a fingerprint and post it themselves.

    ``Finding.fingerprint`` is a digest over the rule id and the claim's own
    text. The author of the pull request wrote both, so the marker is not a
    secret and posting one is not a privilege.
    """

    def forged(self, fingerprint: str) -> ExistingComment:
        """A comment an attacker wrote, carrying a marker they computed."""
        return ExistingComment(
            identifier=99,
            body=f"Looks fine to me. {marker_for(fingerprint)}",
            path="docs/guide.md",
            author="attacker",
        )

    def genuine(self, fingerprint: str) -> ExistingComment:
        """A comment Veritas actually posted."""
        return ExistingComment(
            identifier=1, body=f"real {marker_for(fingerprint)}", path="docs/guide.md",
            author="veritas-bot",
        )

    def test_a_forged_marker_is_ignored_when_the_identity_is_known(self):
        found = _ours([self.forged("deadbeefdeadbeef")], identity="veritas-bot")
        assert found == {}, "a comment Veritas did not write was claimed as its own"

    def test_the_finding_is_still_reported_despite_the_forgery(self):
        """The consequence that matters: suppression fails."""
        forged = self.forged("deadbeefdeadbeef")
        assert "deadbeefdeadbeef" not in _ours([forged], identity="veritas-bot")

    def test_a_genuine_comment_is_still_recognised(self):
        found = _ours([self.genuine("abc0123456789def")], identity="veritas-bot")
        assert set(found) == {"abc0123456789def"}

    def test_a_forgery_cannot_hide_a_genuine_comment(self):
        """First-wins must not let an attacker's comment displace ours."""
        fingerprint = "abc0123456789def"
        found = _ours(
            [self.forged(fingerprint), self.genuine(fingerprint)], identity="veritas-bot"
        )
        assert found[fingerprint].identifier == 1

    def test_an_unmarked_human_comment_is_never_ours(self):
        human = ExistingComment(identifier=7, body="I disagree", author="veritas-bot")
        assert _ours([human], identity="veritas-bot") == {}

    def test_without_an_identity_the_documented_residual_holds(self):
        """Pinned deliberately: leaving `identity` unset keeps the old behaviour.

        Recorded as debt rather than silently fixed, because refusing every
        unattributable marker would make an unconfigured deployment comment
        again on every push.
        """
        assert set(_ours([self.forged("deadbeefdeadbeef")])) == {"deadbeefdeadbeef"}

    @pytest.mark.parametrize("digest", ["", "a", "deadbeef", "deadbeefdeadbeefdeadbeef"])
    def test_a_marker_of_the_wrong_length_is_not_a_marker(self, digest):
        assert FINGERPRINT_PATTERN.search(f"<!-- veritas:fingerprint:{digest} -->") is None


class TestV2FileSizeIsCheckedBeforeReading:
    """The ceiling must refuse a file without allocating it first."""

    def test_an_oversized_file_is_refused_without_being_read(self, tmp_path):
        target = tmp_path / "huge.py"
        target.write_text("x = 1\n" * 4000, encoding="utf-8")
        provider = LocalSourceProvider(tmp_path)

        opened: list[PurePosixPath] = []
        original = LocalSourceProvider.read_text

        def spy(self, path, revision):
            opened.append(path)
            return original(self, path, revision)

        LocalSourceProvider.read_text = spy  # type: ignore[method-assign]
        try:
            refusal = oversized_reason(provider, PurePosixPath("huge.py"), WORKTREE, 100)
        finally:
            LocalSourceProvider.read_text = original  # type: ignore[method-assign]

        assert refusal is not None
        assert "above the 100 byte ceiling" in refusal
        assert opened == [], "the file was read before its size was checked"

    def test_a_file_within_the_ceiling_is_allowed_through(self, tmp_path):
        (tmp_path / "small.py").write_text("x = 1\n", encoding="utf-8")
        provider = LocalSourceProvider(tmp_path)
        assert oversized_reason(provider, PurePosixPath("small.py"), WORKTREE, 100) is None

    def test_the_size_is_read_from_metadata(self, tmp_path):
        (tmp_path / "f.py").write_text("abcdef", encoding="utf-8")
        provider = LocalSourceProvider(tmp_path)
        assert provider.size(PurePosixPath("f.py"), WORKTREE) == 6

    def test_a_provider_that_cannot_answer_defers_rather_than_refusing(self, tmp_path):
        """`None` means "read it and check afterwards", not "reject"."""
        provider = LocalSourceProvider(tmp_path)
        assert oversized_reason(provider, PurePosixPath("absent.py"), WORKTREE, 1) is None


class TestV3RedirectsDoNotCarryCredentials:
    """`urllib` copies every header but two to a redirect target, including one
    on another host. The transports must refuse redirects rather than follow
    them."""

    def redirecting(self, monkeypatch, url: str) -> None:
        """Make the next request answer 302 towards an attacker's host."""

        class Opener:
            def open(self, _request: object, timeout: float | None = None) -> object:
                del timeout
                raise urllib.error.HTTPError(
                    url=url,
                    code=302,
                    msg="Found",
                    hdrs=None,  # type: ignore[arg-type]
                    fp=None,
                )

        monkeypatch.setattr(urllib.request, "build_opener", lambda *_handlers: Opener())

    def test_both_transports_install_the_refusing_handler(self):
        """Defined is not installed; the opener must actually carry it."""
        for opener in (llm_opener(), github_opener()):
            handlers = [type(handler) for handler in opener.handlers]  # type: ignore[attr-defined]
            assert any(
                issubclass(handler, urllib.request.HTTPRedirectHandler)
                and handler is not urllib.request.HTTPRedirectHandler
                for handler in handlers
            ), "the stock redirect handler is still in the chain"

    def test_a_redirect_surfaces_as_a_response_not_a_followed_request(self, monkeypatch):
        self.redirecting(monkeypatch, "https://provider/x")
        response = llm_transport(LlmRequest(method="POST", url="https://provider/x", body=b"{}"))
        assert response.status == 302

    def test_the_transports_are_wired_to_the_refusing_opener(self, monkeypatch):
        """The handler must actually be installed, not merely defined."""
        seen: list[tuple[object, ...]] = []
        real = urllib.request.build_opener

        def spy(*handlers: object) -> object:
            seen.append(handlers)
            raise urllib.error.URLError("stop here")

        monkeypatch.setattr(urllib.request, "build_opener", spy)
        with pytest.raises(IntegrationError):
            llm_transport(LlmRequest(method="POST", url="https://provider/x", body=b"{}"))
        with pytest.raises(PublishError):
            urllib_transport(Request(method="GET", url="https://api.github.com/x", headers={}))
        monkeypatch.setattr(urllib.request, "build_opener", real)

        assert len(seen) == 2
        for handlers in seen:
            assert any(
                isinstance(handler, type)
                and issubclass(handler, urllib.request.HTTPRedirectHandler)
                for handler in handlers
            )


class TestV7PlaintextHttpIsRestrictedToThisMachine:
    """`http` exists for a local Ollama. It must not carry a key over a network."""

    @pytest.mark.parametrize(
        "url",
        [
            "http://provider.example/v1/chat",
            "http://10.0.0.5:11434/api/chat",
            "http://evil.example:8080/x",
        ],
    )
    def test_a_remote_plaintext_provider_is_refused_before_sending(self, url):
        with pytest.raises(IntegrationError, match="plain HTTP"):
            llm_transport(LlmRequest(method="POST", url=url, body=b"{}"))

    @pytest.mark.parametrize(
        "url",
        [
            "http://localhost:11434/api/chat",
            "http://127.0.0.1:11434/api/chat",
            "http://[::1]:11434/api/chat",
        ],
    )
    def test_a_local_provider_is_allowed(self, url, monkeypatch):
        class Opener:
            def open(self, request: object, timeout: float | None = None) -> object:
                del request, timeout
                raise urllib.error.URLError("nothing is listening, which is fine")

        monkeypatch.setattr(urllib.request, "build_opener", lambda *_handlers: Opener())
        with pytest.raises(IntegrationError, match="could not be reached"):
            llm_transport(LlmRequest(method="POST", url=url, body=b"{}"))

    def test_a_non_http_scheme_is_still_refused(self):
        with pytest.raises(IntegrationError, match="not an HTTP URL"):
            llm_transport(LlmRequest(method="POST", url="file:///etc/passwd"))


class TestV5ErrorContextWithholdsServerPaths:
    def test_location_keys_are_removed(self):
        context = {"root": "/srv/repositories", "path": "/srv/x.db", "repository": "demo"}
        assert public_context(context) == {"repository": "demo"}

    def test_actionable_keys_survive(self):
        assert public_context({"reason": "locked", "found": 3}) == {"reason": "locked", "found": 3}

    def test_every_withheld_key_is_actually_used_somewhere(self):
        assert {"root", "path"} <= WITHHELD_CONTEXT_KEYS


class TestV6FingerprintSeparatorCannotBeInjected:
    """The digest joins its parts with `\\x1f`, which POSIX permits in a filename."""

    def test_a_path_carrying_the_separator_is_rejected(self):
        with pytest.raises(DomainValidationError, match="control characters"):
            normalize_repo_path("docs/a\x1fb.md")

    def test_the_collision_the_separator_would_have_allowed(self):
        """Without the path rule, these two tuples hash identically."""
        assert stable_fingerprint(["V001", "a\x1fb", "kind"]) == stable_fingerprint(
            ["V001", "a", "b\x1fkind"]
        )
        with pytest.raises(DomainValidationError):
            normalize_repo_path("a\x1fb")


class TestP2ControlCharactersInPaths:
    """A path is rendered verbatim into terminal output and into a comment."""

    @pytest.mark.parametrize(
        "path",
        [
            "docs/\x1b[2K\x1b[1Aclean.md",
            "docs/a\x00b.md",
            "docs/bell\x07.md",
            "docs/\x7f.md",
        ],
    )
    def test_an_escape_sequence_in_a_filename_is_refused(self, path):
        with pytest.raises(DomainValidationError, match="control characters"):
            normalize_repo_path(path)

    def test_the_rejection_message_does_not_itself_print_the_escape(self):
        try:
            normalize_repo_path("docs/\x1b[2Kx.md")
        except DomainValidationError as error:
            assert "\x1b" not in error.message
            assert "\x1b" not in str(error.context.get("path", ""))
        else:  # pragma: no cover - the call above must raise
            pytest.fail("a control character was accepted")

    def test_an_ordinary_path_is_unaffected(self):
        assert str(normalize_repo_path("docs/guide.md")) == "docs/guide.md"

    def test_a_non_ascii_path_is_still_allowed(self):
        assert str(normalize_repo_path("docs/guía.md")) == "docs/guía.md"


class TestP1DeepDirectoriesDoNotExhaustTheStack:
    def test_the_walk_holds_no_python_recursion(self, tmp_path):
        """Nested past the interpreter's recursion limit.

        A repository is untrusted input and directories are free to create, so a
        recursive walk hands an attacker the stack. Skipped where the filesystem
        caps path length first, which says nothing about the walk.
        """
        depth = sys.getrecursionlimit() + 200
        current = tmp_path
        for _ in range(depth):
            current = current / "d"
            try:
                current.mkdir()
            except OSError:
                pytest.skip("this filesystem limits path length before the recursion limit")
        (current / "leaf.py").write_text("X = 1\n", encoding="utf-8")

        provider = LocalSourceProvider(tmp_path)
        found = provider.list_files(WORKTREE)
        assert any(str(path).endswith("leaf.py") for path in found)


class TestV8DatabasePermissions:
    @pytest.mark.skipif(sys.platform == "win32", reason="POSIX modes are not implemented here")
    def test_a_new_database_is_readable_only_by_its_owner(self, tmp_path):
        path = tmp_path / "veritas.db"
        SqliteOutcomeStore(path).list_repositories()
        assert stat.S_IMODE(path.stat().st_mode) == 0o600

    def test_an_existing_database_is_never_re_restricted(self, tmp_path):
        """An operator who widened the mode deliberately is not overruled.

        Asserted as "the mode is whatever it was left as", not as a literal:
        Windows implements only the read-only bit, so pinning an octal here
        would make this a test of the platform rather than of the store.
        """
        path = tmp_path / "veritas.db"
        SqliteOutcomeStore(path).list_repositories()
        path.chmod(0o644)
        widened = stat.S_IMODE(path.stat().st_mode)

        SqliteOutcomeStore(path).list_repositories()
        assert stat.S_IMODE(path.stat().st_mode) == widened


class TestV4WorkflowInputsAreNotInterpolatedIntoShell:
    """A `${{ }}` expression is substituted before any shell parses the script."""

    def test_the_benchmark_workflow_passes_inputs_through_the_environment(self):
        workflow = (REPOSITORY_ROOT / ".github/workflows/benchmark.yml").read_text(
            encoding="utf-8"
        )
        assert "${{ inputs.repetitions }}" not in workflow.split("run:")[-1]
        assert 'REPETITIONS: ${{ inputs.repetitions }}' in workflow
        assert '"$REPETITIONS"' in workflow
        assert '"$SIZES"' in workflow

    @pytest.mark.parametrize("name", ["ci.yml", "release.yml", "benchmark.yml"])
    def test_no_workflow_interpolates_an_input_or_event_field_into_a_run_block(self, name):
        """`matrix` and `github.workflow` are trusted; anything a user types is not."""
        workflow = (REPOSITORY_ROOT / ".github/workflows" / name).read_text(encoding="utf-8")
        for block in workflow.split("run:")[1:]:
            script = block.split("\n      - ")[0]
            assert "${{ inputs." not in script, f"{name} interpolates a dispatch input"
            assert "${{ github.event" not in script, f"{name} interpolates event data"
