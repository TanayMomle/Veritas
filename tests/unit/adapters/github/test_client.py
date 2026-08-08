"""What the client would send, asserted without pretending a socket exists.

The transport seam is the whole design: every test below inspects a
:class:`Request` rather than a recorded HTTP exchange, so what is under test is
the method, the path and the body - which is what a wrong call gets wrong - and
not whether a fake server was configured the way the fake client expected.
"""

from __future__ import annotations

import io
import json
import urllib.error
import urllib.request
from typing import Any

import pytest

from tests.github import TARGET
from veritas.adapters.github.checks import CheckConclusion, CheckRunRequest
from veritas.adapters.github.client import (
    GITHUB_API_ROOT,
    HttpGitHubClient,
    Request,
    Response,
    StaticTokenProvider,
    urllib_transport,
)
from veritas.adapters.github.review import ReviewComment
from veritas.shared.errors import PublishError


class Recorder:
    """A transport that records requests and replays prepared responses."""

    def __init__(self, *responses: Response) -> None:
        self.requests: list[Request] = []
        self._responses = list(responses) or [Response(status=200, body=b"{}")]

    def __call__(self, request: Request) -> Response:
        self.requests.append(request)
        if len(self._responses) > 1:
            return self._responses.pop(0)
        return self._responses[0]

    @property
    def last(self) -> Request:
        return self.requests[-1]

    def payload(self, index: int = -1) -> dict[str, Any]:
        body = self.requests[index].body
        assert body is not None
        loaded: dict[str, Any] = json.loads(body.decode("utf-8"))
        return loaded


CREDENTIAL = "a-token"


def client(
    *responses: Response, credential: str = CREDENTIAL
) -> tuple[HttpGitHubClient, Recorder]:
    transport = Recorder(*responses)
    provider = StaticTokenProvider(credential)
    return HttpGitHubClient(tokens=provider, transport=transport), transport


CHECK_RUN = CheckRunRequest(
    head_sha="b" * 40,
    conclusion=CheckConclusion.FAILURE,
    title="1 documentation claim proven wrong",
    summary="counters",
    text="detail",
)


class TestStaticTokenProvider:
    def test_it_returns_what_it_was_given(self):
        assert StaticTokenProvider("t").token(None) == "t"

    def test_the_installation_does_not_change_it(self):
        provider = StaticTokenProvider("t")
        assert provider.token(7) == provider.token(None)

    def test_no_token_fails_before_an_unauthenticated_request_is_sent(self):
        with pytest.raises(PublishError):
            StaticTokenProvider("").token(None)

    def test_it_does_not_appear_in_a_repr(self):
        assert "secret-token" not in repr(StaticTokenProvider("secret-token"))


class TestHeaders:
    def test_every_request_is_authenticated_and_version_pinned(self):
        api, transport = client(Response(status=201, body=b'{"id": 5}'))
        api.create_check_run(TARGET, CHECK_RUN)
        headers = transport.last.headers
        assert headers["Authorization"] == "Bearer a-token"
        assert headers["X-GitHub-Api-Version"] == "2022-11-28"
        assert headers["Accept"] == "application/vnd.github+json"

    def test_the_api_root_is_configurable_for_enterprise(self):
        transport = Recorder(Response(status=201, body=b'{"id": 5}'))
        api = HttpGitHubClient(
            tokens=StaticTokenProvider("t"),
            api_root="https://git.example.com/api/v3",
            transport=transport,
        )
        api.create_check_run(TARGET, CHECK_RUN)
        assert transport.last.url.startswith("https://git.example.com/api/v3/")

    def test_it_defaults_to_github(self):
        api, transport = client(Response(status=201, body=b'{"id": 5}'))
        api.create_check_run(TARGET, CHECK_RUN)
        assert transport.last.url.startswith(GITHUB_API_ROOT)


class TestCheckRuns:
    def test_creating_one_posts_to_the_repository(self):
        api, transport = client(Response(status=201, body=b'{"id": 5}'))
        assert api.create_check_run(TARGET, CHECK_RUN) == 5
        assert transport.last.method == "POST"
        assert transport.last.url.endswith("/repos/acme/widgets/check-runs")

    def test_the_payload_carries_the_conclusion_and_the_output(self):
        api, transport = client(Response(status=201, body=b'{"id": 5}'))
        api.create_check_run(TARGET, CHECK_RUN)
        payload = transport.payload()
        assert payload["head_sha"] == "b" * 40
        assert payload["status"] == "completed"
        assert payload["conclusion"] == "failure"
        assert payload["output"]["title"] == "1 documentation claim proven wrong"

    def test_a_run_still_going_has_a_status_but_no_conclusion(self):
        api, transport = client(Response(status=201, body=b'{"id": 5}'))
        api.create_check_run(TARGET, CheckRunRequest("sha", None, "Analysing", "wait"))
        payload = transport.payload()
        assert payload["status"] == "in_progress"
        assert "conclusion" not in payload

    def test_a_response_without_an_id_is_a_failure(self):
        api, _ = client(Response(status=201, body=b"{}"))
        with pytest.raises(PublishError):
            api.create_check_run(TARGET, CHECK_RUN)

    def test_updating_one_patches_it_by_id(self):
        api, transport = client(Response(status=200, body=b"{}"))
        api.update_check_run(TARGET, 5, CHECK_RUN)
        assert transport.last.method == "PATCH"
        assert transport.last.url.endswith("/repos/acme/widgets/check-runs/5")


class TestReviewComments:
    def test_they_are_posted_as_one_review(self):
        """One review is one notification; thirty calls is thirty."""
        api, transport = client(Response(status=200, body=b"{}"))
        comments = [
            ReviewComment(path="docs/a.md", line=1, body="one", fingerprint="f1"),
            ReviewComment(path="docs/b.md", line=2, body="two", fingerprint="f2"),
        ]
        api.create_review_comments(TARGET, comments, "summary")
        assert len(transport.requests) == 1
        assert transport.last.url.endswith("/repos/acme/widgets/pulls/42/reviews")
        payload = transport.payload()
        assert payload["event"] == "COMMENT"
        assert payload["commit_id"] == "b" * 40
        assert [item["path"] for item in payload["comments"]] == ["docs/a.md", "docs/b.md"]

    def test_a_review_never_requests_changes(self):
        api, transport = client(Response(status=200, body=b"{}"))
        api.create_review_comments(TARGET, [], "summary")
        assert transport.payload()["event"] == "COMMENT"

    def test_updating_one_patches_it_by_id(self):
        api, transport = client(Response(status=200, body=b"{}"))
        api.update_review_comment(TARGET, 88, "revised")
        assert transport.last.method == "PATCH"
        assert transport.last.url.endswith("/repos/acme/widgets/pulls/comments/88")
        assert transport.payload() == {"body": "revised"}

    def test_listing_returns_what_the_forge_holds(self):
        body = json.dumps([{"id": 1, "body": "hello", "path": "docs/a.md"}]).encode()
        api, _ = client(Response(status=200, body=body))
        listed = api.list_review_comments(TARGET)
        assert [item.identifier for item in listed] == [1]
        assert listed[0].body == "hello"

    def test_listing_follows_pages_until_one_is_short(self):
        full = json.dumps([{"id": index, "body": "x"} for index in range(100)]).encode()
        rest = json.dumps([{"id": 999, "body": "y"}]).encode()
        api, transport = client(Response(status=200, body=full), Response(status=200, body=rest))
        assert len(api.list_review_comments(TARGET)) == 101
        assert len(transport.requests) == 2
        assert "page=2" in transport.requests[1].url

    def test_an_empty_page_ends_the_listing(self):
        api, transport = client(Response(status=200, body=b"[]"))
        assert api.list_review_comments(TARGET) == ()
        assert len(transport.requests) == 1

    def test_a_malformed_item_is_read_defensively_rather_than_refused(self):
        """A comment this cannot read has no fingerprint, so it is never touched."""
        body = json.dumps([{"id": "not-a-number"}]).encode()
        api, _ = client(Response(status=200, body=body))
        listed = api.list_review_comments(TARGET)
        assert listed[0].identifier == 0
        assert listed[0].body == ""


class TestFailure:
    @pytest.mark.parametrize("status", [400, 401, 403, 404, 422, 500])
    def test_any_non_success_status_is_a_publish_error(self, status):
        api, _ = client(Response(status=status, body=b'{"message": "no"}'))
        with pytest.raises(PublishError) as failure:
            api.create_check_run(TARGET, CHECK_RUN)
        assert failure.value.context["status"] == status

    def test_the_error_names_what_was_attempted(self):
        api, _ = client(Response(status=403, body=b"forbidden"))
        with pytest.raises(PublishError) as failure:
            api.update_review_comment(TARGET, 1, "body")
        assert failure.value.context["method"] == "PATCH"
        assert "comments/1" in str(failure.value.context["path"])

    def test_a_body_that_is_not_json_is_none_rather_than_an_error(self):
        assert Response(status=200, body=b"<html>").json() is None
        assert Response(status=204).json() is None

    def test_a_non_http_api_root_is_refused(self):
        api = HttpGitHubClient(
            tokens=StaticTokenProvider("t"), api_root="file:///etc"
        )
        with pytest.raises(PublishError):
            api.create_check_run(TARGET, CHECK_RUN)


class TestTheStandardLibraryTransport:
    """The one piece of production code that opens a socket."""

    def send(self, monkeypatch, answer: object) -> Response:
        # Patched at the opener rather than at `urlopen`: the transport builds
        # its own opener so that redirects can be refused, and a test that still
        # patched `urlopen` would pass while testing nothing.
        class Opener:
            def open(self, request: object, timeout: float | None = None) -> object:
                del request, timeout
                if isinstance(answer, BaseException):
                    raise answer
                return answer

        monkeypatch.setattr(urllib.request, "build_opener", lambda *_handlers: Opener())
        return urllib_transport(
            Request(method="GET", url="https://api.github.com/x", headers={})
        )

    def test_a_success_is_returned_whole(self, monkeypatch):
        self_ = self

        class Answer:
            status = 200

            def read(self) -> bytes:
                return b'{"ok": true}'

            def __enter__(self) -> Answer:
                return self

            def __exit__(self, *args: object) -> None:
                return None

        response = self_.send(monkeypatch, Answer())
        assert response.status == 200
        assert response.json() == {"ok": True}

    def test_an_http_error_is_a_response_rather_than_an_exception(self, monkeypatch):
        """A 404 means different things to a check run and to a comment."""
        error = urllib.error.HTTPError(
            url="https://api.github.com/x",
            code=404,
            msg="Not Found",
            hdrs=None,  # type: ignore[arg-type]
            fp=io.BytesIO(b'{"message": "Not Found"}'),
        )
        response = self.send(monkeypatch, error)
        assert response.status == 404
        assert response.json() == {"message": "Not Found"}

    @pytest.mark.parametrize(
        "failure",
        [urllib.error.URLError("no route to host"), TimeoutError(), OSError("reset")],
    )
    def test_a_network_failure_is_a_publish_error(self, monkeypatch, failure):
        with pytest.raises(PublishError) as raised:
            self.send(monkeypatch, failure)
        assert "could not be reached" in raised.value.message
