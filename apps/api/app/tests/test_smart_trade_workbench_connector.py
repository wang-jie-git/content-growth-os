"""The Smart Trade Workbench connector stays strictly read-only."""

from __future__ import annotations

import httpx

from app.domains.connectors import policy
from app.domains.connectors.registry import DEFAULT_WORKBENCH_URL, spec_for
from app.domains.connectors.workbench import CONNECTOR, fetch_workbench


class Poster:
    def __init__(self, payload) -> None:
        self.payload = payload
        self.calls: list[tuple[str, dict, dict]] = []

    def __call__(self, url, body, headers):
        self.calls.append((url, body, headers))
        if isinstance(self.payload, Exception):
            raise self.payload
        return self.payload


def _reply(result: dict) -> dict:
    return {"jsonrpc": "2.0", "id": 1, "result": result}


def _text_result(text: str, *, is_error: bool = False) -> dict:
    return _reply({"content": [{"type": "text", "text": text}], "isError": is_error})


CONFIG = {"base_url": None, "api_key": "workbench-token"}


def test_connector_spec_is_mcp_read_only_and_disabled_by_default() -> None:
    spec = spec_for(CONNECTOR)
    assert spec is not None
    assert spec.kind == "mcp"
    assert spec.read_only is True
    assert spec.default_enabled is False
    assert spec.default_base_url == DEFAULT_WORKBENCH_URL


def test_missing_token_does_not_send_request() -> None:
    poster = Poster(_text_result("{}"))
    result = fetch_workbench({}, http_post=poster, config={"base_url": None, "api_key": None})
    assert result.ok is False
    assert result.error_kind == "bad_request"
    assert poster.calls == []


def test_forbidden_tool_is_rejected_before_network() -> None:
    poster = Poster(_text_result("{}"))
    for tool in ("dispatch_task", "propose_action", "wb_skill_install", "*"):
        result = fetch_workbench({"tool": tool}, http_post=poster, config=CONFIG)
        assert result.ok is False
        assert result.error_kind == "bad_request"
    assert poster.calls == []


def test_allowlisted_tool_sends_bearer_json_rpc_and_parses_json_text() -> None:
    poster = Poster(_text_result('{"brands":[{"id":"b1","name":"Aurora"}],"count":1}'))
    result = fetch_workbench(
        {"tool": "wb_state", "arguments": {"scope": "brands"}}, http_post=poster, config=CONFIG
    )
    assert result.ok is True
    assert result.data["count"] == 1
    url, body, headers = poster.calls[0]
    assert url == DEFAULT_WORKBENCH_URL
    assert headers["Authorization"] == "Bearer workbench-token"
    assert body["method"] == "tools/call"
    assert body["params"] == {"name": "wb_state", "arguments": {"scope": "brands"}}


def test_operator_endpoint_override() -> None:
    poster = Poster(_text_result("not-json"))
    result = fetch_workbench(
        {"tool": "wb_skills_list"},
        http_post=poster,
        config={"base_url": "http://127.0.0.1:4399/api/mcp", "api_key": "t"},
    )
    assert result.ok is True
    assert result.data["raw"] == "not-json"
    assert poster.calls[0][0] == "http://127.0.0.1:4399/api/mcp"


def test_json_rpc_error_is_unavailable() -> None:
    result = fetch_workbench(
        {"tool": "wb_state"},
        http_post=Poster({"jsonrpc": "2.0", "id": 1, "error": {"message": "unknown tool"}}),
        config=CONFIG,
    )
    assert result.ok is False
    assert result.error_kind == "unavailable"


def test_is_error_is_unavailable() -> None:
    result = fetch_workbench(
        {"tool": "wb_state"}, http_post=Poster(_text_result("token expired", is_error=True)), config=CONFIG
    )
    assert result.ok is False
    assert result.error_kind == "unavailable"
    assert "token expired" in result.message


def test_http_401_and_403_are_bad_request() -> None:
    for code in (401, 403):
        class Response:
            status_code = code

            def json(self):
                return {}

        old = httpx.post
        try:
            httpx.post = lambda *args, **kwargs: Response()
            result = fetch_workbench({"tool": "wb_state"}, config=CONFIG)
        finally:
            httpx.post = old
        assert result.ok is False
        assert result.error_kind == "bad_request"


def test_transport_failure_is_unavailable() -> None:
    def boom(url, body, headers):
        raise httpx.ConnectError("connection refused")

    result = fetch_workbench({"tool": "wb_state"}, http_post=boom, config=CONFIG)
    assert result.ok is False
    assert result.error_kind == "unavailable"


def test_non_object_and_missing_result_are_invalid_response() -> None:
    result = fetch_workbench({"tool": "wb_state"}, http_post=Poster(["not", "object"]), config=CONFIG)
    assert result.ok is False
    assert result.error_kind == "invalid_response"
    result = fetch_workbench({"tool": "wb_state"}, http_post=Poster({"jsonrpc": "2.0"}), config=CONFIG)
    assert result.ok is False
    assert result.error_kind == "invalid_response"


def test_breaker_cleanup() -> None:
    policy.reset_breakers()
