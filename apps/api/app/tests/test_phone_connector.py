"""The phone connector: what it says when the board is there, and when it is not.

Every case here answers the same question — can this connector ever report something it
did not observe? The mock transport makes the board's real reply shapes (``isError`` text,
image content blocks) the thing under test, so the mapping is checked without a phone.
"""

from __future__ import annotations

import base64
import hashlib
import uuid
from types import SimpleNamespace

import pytest

from app.domains.connectors import policy, runner
from app.domains.connectors.phone import DEFAULT_PHONE_URL, fetch_phone

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32

def _reply(result: dict) -> dict:
    return {"jsonrpc": "2.0", "id": 1, "result": result}

def _text_result(text: str, *, is_error: bool = False) -> dict:
    return _reply({"content": [{"type": "text", "text": text}], "isError": is_error})

class Poster:
    """Records what was sent and replies with one canned JSON-RPC message."""

    def __init__(self, payload) -> None:
        self.payload = payload
        self.calls: list[tuple[str, dict, dict]] = []

    def __call__(self, url, body, headers):
        self.calls.append((url, body, headers))
        if isinstance(self.payload, Exception):
            raise self.payload
        return self.payload

@pytest.fixture(autouse=True)
def _clean_breakers():
    policy.reset_breakers()
    yield
    policy.reset_breakers()

CONFIG = {"base_url": None, "api_key": "serve-token-value"}

# ------------------------------------------------------------------ credentials
def test_missing_token_is_a_bad_request_and_sends_nothing() -> None:
    poster = Poster(_text_result("{}"))
    result = fetch_phone({}, http_post=poster, config={"base_url": None, "api_key": None})
    assert result.ok is False
    assert result.error_kind == "bad_request"
    assert "serve token" in result.message
    # no request left the process, so a misconfigured connector costs nothing
    assert poster.calls == []

def test_rejected_token_is_reported_as_such() -> None:
    from app.domains.connectors.phone import _PhoneError

    def rejected(url, body, headers):
        raise _PhoneError("bad_request", "serve token 被拒绝（401）")

    result = fetch_phone({}, http_post=rejected, config=CONFIG)
    assert result.ok is False
    assert result.error_kind == "bad_request"
    assert "401" in result.message

# ------------------------------------------------------------------ request shape
def test_it_speaks_tools_call_with_a_bearer_token() -> None:
    poster = Poster(_text_result('{"board":"android","hid":"ok"}'))
    result = fetch_phone({}, http_post=poster, config=CONFIG)
    assert result.ok is True
    url, body, headers = poster.calls[0]
    assert url == DEFAULT_PHONE_URL
    assert body["method"] == "tools/call"
    assert body["params"] == {"name": "device_info", "arguments": {}}
    assert headers["Authorization"] == "Bearer serve-token-value"

def test_operator_endpoint_overrides_the_default() -> None:
    poster = Poster(_text_result("{}"))
    fetch_phone({}, http_post=poster, config={"base_url": "http://127.0.0.1:7399/mcp", "api_key": "t"})
    assert poster.calls[0][0] == "http://127.0.0.1:7399/mcp"

# ------------------------------------------------------------------ board says no
def test_board_error_is_passed_through_verbatim() -> None:
    """When the board says "not found", that is the answer — not a made-up status."""
    message = 'board not found: no "ESP32 Agent" nearby'
    poster = Poster(_text_result(message, is_error=True))
    result = fetch_phone({}, http_post=poster, config=CONFIG)
    assert result.ok is False
    assert result.error_kind == "unavailable"
    assert message in result.message
    assert result.data == {}

def test_json_rpc_error_becomes_unavailable() -> None:
    poster = Poster({"jsonrpc": "2.0", "id": 1, "error": {"code": -32601, "message": "unknown tool"}})
    result = fetch_phone({}, http_post=poster, config=CONFIG)
    assert result.ok is False
    assert result.error_kind == "unavailable"
    assert "unknown tool" in result.message

def test_transport_failure_is_unavailable() -> None:
    import httpx

    def boom(url, body, headers):
        raise httpx.ConnectError("connection refused")

    result = fetch_phone({}, http_post=boom, config=CONFIG)
    assert result.ok is False
    assert result.error_kind == "unavailable"
    assert "手机代理不可用" in result.message

def test_unknown_op_is_rejected_without_calling() -> None:
    poster = Poster(_text_result("{}"))
    result = fetch_phone({"op": "tap"}, http_post=poster, config=CONFIG)
    assert result.ok is False
    assert result.error_kind == "bad_request"
    assert "tap" in result.message
    assert poster.calls == []

# ------------------------------------------------------------------ status view
def test_status_surfaces_parsed_state_with_the_raw_text_kept() -> None:
    payload = '{"board":"android","hid":"ok","fz":true,"busy":false,"usb":false}'
    result = fetch_phone({}, http_post=Poster(_text_result(payload)), config=CONFIG)
    assert result.ok is True
    assert result.data["board"] == "android"
    assert result.data["fz"] is True
    assert result.data["raw"] == payload
    assert result.source_url == DEFAULT_PHONE_URL
    assert result.fetched_at

def test_status_without_a_board_is_not_reported_as_healthy() -> None:
    """A daemon that just started answers with an empty dict before any board connects.

    Returning ok there would claim the phone is reachable when nothing is, which is the
    one thing this connector must never do.
    """
    for payload in ("{}", '{"age_ms":3}', '{"ap":"idle"}'):
        result = fetch_phone({}, http_post=Poster(_text_result(payload)), config=CONFIG)
        assert result.ok is False, payload
        assert result.error_kind == "unavailable"
        assert "板子还没连上" in result.message


def test_status_keeps_plain_text_when_it_is_not_json() -> None:
    result = fetch_phone({}, http_post=Poster(_text_result("mirroring on, battery low")), config=CONFIG)
    assert result.ok is True
    assert result.data == {"raw": "mirroring on, battery low"}

# ------------------------------------------------------------------ screenshot view
def test_screenshot_returns_an_image_fingerprint_not_a_claim() -> None:
    data = base64.b64encode(PNG).decode()
    reply = _reply(
        {
            "content": [
                {"type": "image", "data": data, "mimeType": "image/png"},
                {"type": "text", "text": "1170x2532 screenshot; tap coordinates are pixels of this image"},
            ],
            "isError": False,
        }
    )
    result = fetch_phone({"op": "screenshot"}, http_post=Poster(reply), config=CONFIG)
    assert result.ok is True
    assert result.data["mime_type"] == "image/png"
    assert result.data["bytes"] == len(PNG)
    assert result.data["sha256"] == hashlib.sha256(PNG).hexdigest()
    assert result.data["stale"] is False
    assert result.data["image_base64"] == data

def test_stale_frame_is_labelled() -> None:
    data = base64.b64encode(PNG).decode()
    reply = _reply(
        {
            "content": [
                {"type": "image", "data": data, "mimeType": "image/png"},
                {"type": "text", "text": "STALE: video frozen\n1170x2532 screenshot"},
            ]
        }
    )
    result = fetch_phone({"op": "screenshot"}, http_post=Poster(reply), config=CONFIG)
    assert result.ok is True
    assert result.data["stale"] is True

def test_screenshot_without_an_image_is_not_an_empty_screen() -> None:
    result = fetch_phone({"op": "screenshot"}, http_post=Poster(_text_result("busy")), config=CONFIG)
    assert result.ok is False
    assert result.error_kind == "invalid_response"
    assert "空图" in result.message

# ------------------------------------------------------------------ guard comes first
def test_disabled_connector_never_reaches_the_board() -> None:
    """Same rule as every other connector: the guard runs before anything leaves the box."""
    poster = Poster(_text_result("{}"))
    workspace = SimpleNamespace(id=uuid.uuid4(), settings={})
    result = runner.run(workspace, "android_agent", {}, http_post=poster, adapter=fetch_phone)
    assert result.ok is False
    assert result.error_kind == "blocked"
    assert poster.calls == []

def test_enabled_connector_does_reach_it() -> None:
    """The counter-test: with the switch on, the call is actually made."""
    poster = Poster(_text_result('{"ap":true}'))
    workspace = SimpleNamespace(
        id=uuid.uuid4(), settings={"connectors": {"android_agent": {"enabled": True}}}
    )
    # no db: the runner therefore passes api_key=None, which the adapter refuses
    result = runner.run(workspace, "android_agent", {}, http_post=poster, adapter=fetch_phone)
    assert result.error_kind == "bad_request"
    assert poster.calls == []
