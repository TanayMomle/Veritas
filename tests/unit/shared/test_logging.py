"""Logs must be queryable by field, and context must survive nesting."""

from __future__ import annotations

import io
import json
import logging

import pytest

from veritas.shared.logging import (
    ROOT_LOGGER_NAME,
    configure_logging,
    current_log_context,
    get_logger,
    log_context,
)


@pytest.fixture
def stream():
    buffer = io.StringIO()
    yield buffer
    logger = logging.getLogger(ROOT_LOGGER_NAME)
    for handler in tuple(logger.handlers):
        logger.removeHandler(handler)
        handler.close()
    logger.addHandler(logging.NullHandler())
    logger.setLevel(logging.NOTSET)
    logger.propagate = False


def emit_json(
    stream: io.StringIO, message: str = "analysis finished", **extra: object
) -> dict[str, object]:
    configure_logging(logging.INFO, "json", stream=stream)
    get_logger("veritas.test").info(message, extra=extra)
    parsed: dict[str, object] = json.loads(stream.getvalue().strip())
    return parsed


class TestGetLogger:
    def test_namespaces_module_loggers(self):
        assert get_logger("veritas.analysis.rules").name == "veritas.analysis.rules"
        assert get_logger("analysis.rules").name == "veritas.analysis.rules"
        assert get_logger(ROOT_LOGGER_NAME).name == ROOT_LOGGER_NAME


class TestJsonFormat:
    def test_emits_the_standard_fields(self, stream):
        document = emit_json(stream)
        assert document["level"] == "INFO"
        assert document["logger"] == "veritas.test"
        assert document["message"] == "analysis finished"
        assert "timestamp" in document

    def test_extra_fields_become_top_level_keys(self, stream):
        document = emit_json(stream, findings=3, repository="acme/widgets")
        assert document["findings"] == 3
        assert document["repository"] == "acme/widgets"

    def test_serialises_unjsonable_values_rather_than_failing(self, stream):
        document = emit_json(stream, target=object())
        assert isinstance(document["target"], str)

    def test_includes_the_traceback_for_exceptions(self, stream):
        def explode() -> None:
            raise ValueError("boom")

        configure_logging(logging.INFO, "json", stream=stream)
        try:
            explode()
        except ValueError:
            get_logger("veritas.test").exception("failed")
        document = json.loads(stream.getvalue().strip())
        assert "ValueError: boom" in document["exception"]


class TestConsoleFormat:
    def test_renders_a_readable_line(self, stream):
        configure_logging(logging.INFO, "console", stream=stream)
        get_logger("veritas.test").info("analysis finished", extra={"findings": 3})
        line = stream.getvalue().strip()
        assert "INFO" in line
        assert "veritas.test analysis finished" in line
        assert "findings=3" in line

    def test_includes_the_traceback_for_exceptions(self, stream):
        def explode() -> None:
            raise ValueError("boom")

        configure_logging(logging.INFO, "console", stream=stream)
        try:
            explode()
        except ValueError:
            get_logger("veritas.test").exception("failed")
        assert "ValueError: boom" in stream.getvalue()


class TestLogContext:
    def test_context_is_attached_to_records(self, stream):
        configure_logging(logging.INFO, "json", stream=stream)
        with log_context(analysis_id="run-1"):
            get_logger("veritas.test").info("started")
        assert json.loads(stream.getvalue().strip())["analysis_id"] == "run-1"

    def test_scopes_nest_and_inner_keys_win(self, stream):
        configure_logging(logging.INFO, "json", stream=stream)
        with log_context(analysis_id="run-1", stage="parse"), log_context(stage="verify"):
            get_logger("veritas.test").info("nested")
        document = json.loads(stream.getvalue().strip())
        assert document["analysis_id"] == "run-1"
        assert document["stage"] == "verify"

    def test_context_is_restored_after_an_exception(self):
        with pytest.raises(RuntimeError), log_context(analysis_id="run-1"):
            raise RuntimeError("boom")
        assert current_log_context() == {}

    def test_context_does_not_leak_between_scopes(self, stream):
        configure_logging(logging.INFO, "json", stream=stream)
        with log_context(analysis_id="run-1"):
            pass
        get_logger("veritas.test").info("after")
        assert "analysis_id" not in json.loads(stream.getvalue().strip())


class TestConfiguration:
    def test_repeated_configuration_does_not_duplicate_output(self, stream):
        configure_logging(logging.INFO, "json", stream=stream)
        configure_logging(logging.INFO, "json", stream=stream)
        get_logger("veritas.test").info("once")
        assert len(stream.getvalue().strip().splitlines()) == 1

    def test_level_is_honoured(self, stream):
        configure_logging(logging.WARNING, "json", stream=stream)
        get_logger("veritas.test").info("suppressed")
        assert stream.getvalue() == ""

    def test_veritas_records_do_not_propagate_to_the_root_logger(self, stream):
        root_stream = io.StringIO()
        root_handler = logging.StreamHandler(root_stream)
        logging.getLogger().addHandler(root_handler)
        try:
            configure_logging(logging.INFO, "json", stream=stream)
            get_logger("veritas.test").info("scoped")
        finally:
            logging.getLogger().removeHandler(root_handler)
            root_handler.close()
        assert root_stream.getvalue() == ""
