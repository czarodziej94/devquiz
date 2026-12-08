import json
import logging

from httpx import AsyncClient

from app.logging_config import JsonFormatter, request_id_var


def record(msg: str, level: int = logging.WARNING, exc_info: object = None) -> logging.LogRecord:
    return logging.LogRecord("app.test", level, __file__, 1, msg, None, exc_info)  # type: ignore[arg-type]


def test_a_line_is_json_with_the_severity_cloud_logging_reads() -> None:
    line = json.loads(JsonFormatter().format(record("something happened")))

    assert line["severity"] == "WARNING"
    assert line["message"] == "something happened"
    assert "request_id" not in line


def test_the_request_id_is_added_while_a_request_is_being_handled() -> None:
    token = request_id_var.set("abc123")
    try:
        line = json.loads(JsonFormatter().format(record("x")))
    finally:
        request_id_var.reset(token)

    assert line["request_id"] == "abc123"


def test_exceptions_are_kept_in_one_line() -> None:
    try:
        raise ValueError("boom")
    except ValueError:
        import sys

        text = JsonFormatter().format(record("failed", logging.ERROR, sys.exc_info()))

    assert "\n" not in text
    assert "ValueError: boom" in json.loads(text)["exception"]


async def test_every_response_has_a_server_generated_request_id(client: AsyncClient) -> None:
    resp = await client.get("/api/health", headers={"X-Request-ID": "forged"})

    assert resp.headers["x-request-id"] != "forged"
    assert len(resp.headers["x-request-id"]) == 32


async def test_a_request_refused_by_the_origin_check_still_gets_an_id(
    client: AsyncClient,
) -> None:
    client.cookies.set("dq_session", "x")

    resp = await client.post("/api/auth/logout")  # no Origin header

    assert resp.status_code == 403
    assert "x-request-id" in resp.headers
