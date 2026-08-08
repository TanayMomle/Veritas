"""The transport: what it sends, and what it refuses to raise."""

from __future__ import annotations

import io
import urllib.error
import urllib.request

import pytest

from veritas.adapters.llm.transport import (
    DEFAULT_TIMEOUT_SECONDS,
    MAX_ERROR_DETAIL,
    Request,
    Response,
    encode,
    urllib_transport,
)
from veritas.shared.errors import IntegrationError


class TestRequest:
    def test_it_carries_its_own_timeout(self):
        # On the request rather than the transport, so a caller's timeout
        # survives a transport it did not build.
        assert Request(method="POST", url="https://x").timeout_seconds == DEFAULT_TIMEOUT_SECONDS

    def test_a_body_is_compact_utf8_json(self):
        assert encode({"model": "m", "prompt": "é"}) == b'{"model": "m", "prompt": "\\u00e9"}'


class TestResponse:
    def test_it_parses_a_json_body(self):
        assert Response(status=200, body=b'{"a": 1}').json() == {"a": 1}

    @pytest.mark.parametrize("body", [b"", b"<html>nope</html>", b"\xff\xfe"])
    def test_a_body_that_is_not_json_is_none_rather_than_an_exception(self, body):
        assert Response(status=500, body=body).json() is None

    @pytest.mark.parametrize(
        ("status", "ok"), [(200, True), (204, True), (299, True), (400, False)]
    )
    def test_it_knows_the_success_range(self, status, ok):
        assert Response(status=status).ok is ok

    def test_the_error_detail_is_bounded(self):
        detail = Response(status=500, body=b"x" * (MAX_ERROR_DETAIL * 2)).detail()
        assert len(detail) == MAX_ERROR_DETAIL


class TestTheStandardLibraryTransport:
    """The one piece of the AI subsystem that opens a socket."""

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
        return urllib_transport(Request(method="POST", url="https://provider/x", body=b"{}"))

    def test_a_success_is_returned_whole(self, monkeypatch):
        class Answer:
            status = 200

            def read(self) -> bytes:
                return b'{"ok": true}'

            def __enter__(self) -> Answer:
                return self

            def __exit__(self, *args: object) -> None:
                return None

        response = self.send(monkeypatch, Answer())
        assert response.status == 200
        assert response.json() == {"ok": True}

    def test_an_http_error_is_a_response_rather_than_an_exception(self, monkeypatch):
        # A 429 and a 400 mean different things, and the adapter that knows is
        # the one that gets to decide.
        error = urllib.error.HTTPError(
            url="https://provider/x",
            code=429,
            msg="Too Many Requests",
            hdrs=None,  # type: ignore[arg-type]
            fp=io.BytesIO(b'{"error": "slow down"}'),
        )
        response = self.send(monkeypatch, error)
        assert response.status == 429
        assert response.json() == {"error": "slow down"}


class TestSending:
    def test_a_non_http_url_is_refused_before_anything_is_sent(self):
        with pytest.raises(IntegrationError, match="not an HTTP URL"):
            urllib_transport(Request(method="POST", url="file:///etc/passwd"))

    def test_an_unreachable_host_becomes_an_integration_error(self):
        request = Request(
            method="POST",
            url="http://127.0.0.1:1/completions",
            body=b"{}",
            timeout_seconds=0.25,
        )
        with pytest.raises(IntegrationError, match="could not be reached"):
            urllib_transport(request)

    def test_the_failure_never_carries_the_credential(self):
        request = Request(
            method="POST",
            url="http://127.0.0.1:1/completions",
            headers={"Authorization": "Bearer super-secret"},
            timeout_seconds=0.25,
        )
        with pytest.raises(IntegrationError) as raised:
            urllib_transport(request)
        assert "super-secret" not in str(raised.value)
