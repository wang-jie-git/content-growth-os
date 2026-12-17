"""Phone control through an ESP32 board, over the board tool's own local endpoint.

CGOS never speaks Bluetooth. The board is reached by ``esp32agent serve`` running on a
machine that is allowed to use Bluetooth, and CGOS only makes HTTP calls to it:

    esp32agent serve --listen 127.0.0.1:7300      # on a machine with Bluetooth access
    esp32agent serve token                        # paste into the connector's API key

That split matters. A launchd-run API process has no Bluetooth permission, so calling the
CLI from here would fail with "bluetooth unavailable" forever. ``serve`` hands the
Bluetooth work to a process the operator started, keeps one tool call in flight at a time
(so two agents cannot interleave their taps), and refuses requests from a foreign Origin.

This module is the **read** half: is a phone reachable, and what is on its screen. Acting
on the phone (tap / swipe / type) is a separate decision — see
``docs/task-plans/phone-agent-integration.md``.

The phone this drives is **Android**, not iPhone: the upstream CLI is named
``esp32agent`` and its help still says "iPhone", but an Android build reports ``abs: 1``
and gets its frames from the phone's own MediaProjection screen share rather than AirPlay
(``cli/internal/daemon/android.go``). Nothing in this adapter is OS-specific — it reads
whatever the board reports — but the setup steps differ, so do not repeat the iPhone
instructions here.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from typing import Any

import httpx

from app.domains.connectors.registry import DEFAULT_PHONE_URL
from app.domains.connectors.result import ConnectorResult, failure, success

CONNECTOR = "android_agent"
# Any one of these means the daemon actually spoke to a board. Present together in every
# real reply; absent together in the empty answer a freshly started daemon gives.
BOARD_FIELDS = frozenset({"board", "hid", "fw", "abs"})
HTTP_TIMEOUT_SECONDS = 20.0
# A screenshot is a few megabytes of base64; refuse to hand back something absurd rather
# than quietly filling a response or a log with it.
MAX_IMAGE_BYTES = 8 * 1024 * 1024

# url, JSON-RPC body, headers -> parsed JSON reply. Injectable so tests never touch a port.
HttpPost = Callable[[str, dict[str, Any], dict[str, str]], Any]

class _PhoneError(Exception):
    """A failure with the connector error kind already decided."""

    def __init__(self, kind: str, message: str) -> None:
        super().__init__(message)
        self.kind = kind
        self.message = message

def _default_post(url: str, body: dict[str, Any], headers: dict[str, str]) -> Any:
    try:
        resp = httpx.post(url, json=body, headers=headers, timeout=HTTP_TIMEOUT_SECONDS)
    except httpx.HTTPError as exc:
        raise _PhoneError("unavailable", f"手机代理不可用：{exc}") from exc
    if resp.status_code == 401:
        raise _PhoneError(
            "bad_request",
            "serve token 被拒绝（401）。在跑 esp32agent serve 的机器上执行 esp32agent serve token，把值填进 API Key",
        )
    if resp.status_code == 403:
        raise _PhoneError("bad_request", "serve 拒绝了请求来源（403 Origin）。只允许本机来源。")
    if resp.status_code != 200:
        raise _PhoneError("unavailable", f"手机代理返回 HTTP {resp.status_code}")
    try:
        return resp.json()
    except ValueError as exc:
        raise _PhoneError("invalid_response", f"手机代理返回的不是 JSON：{exc}") from exc

def _endpoint(config: dict[str, Any] | None) -> str:
    base = (config or {}).get("base_url")
    return base.strip() if isinstance(base, str) and base.strip() else DEFAULT_PHONE_URL

def _call(
    config: dict[str, Any] | None, tool: str, arguments: dict[str, Any], http_post: HttpPost | None
) -> tuple[dict[str, Any], str]:
    """One MCP ``tools/call``. Returns (result object, endpoint) or raises _PhoneError."""
    token = (config or {}).get("api_key")
    if not isinstance(token, str) or not token.strip():
        raise _PhoneError(
            "bad_request",
            "还没有 serve token。先在一台能用蓝牙的机器上跑 esp32agent serve，"
            "再用 esp32agent serve token 取 token，填进这里",
        )
    url = _endpoint(config)
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": tool, "arguments": arguments},
    }
    headers = {"Authorization": f"Bearer {token.strip()}", "Content-Type": "application/json"}
    try:
        payload = (http_post or _default_post)(url, body, headers)
    except _PhoneError:
        raise
    except httpx.HTTPError as exc:
        # Covers any transport, injected or default: a dead endpoint is "unavailable",
        # never an empty answer.
        raise _PhoneError("unavailable", f"手机代理不可用：{exc}") from exc

    if not isinstance(payload, dict):
        raise _PhoneError("invalid_response", "手机代理返回的结构不是 JSON 对象")
    if payload.get("error"):
        err = payload["error"] if isinstance(payload["error"], dict) else {"message": payload["error"]}
        raise _PhoneError("unavailable", f"手机代理报错：{err.get('message') or err}")
    result = payload.get("result")
    if not isinstance(result, dict):
        raise _PhoneError("invalid_response", "手机代理没有返回 result")

    texts = [
        str(item.get("text", ""))
        for item in (result.get("content") or [])
        if isinstance(item, dict) and item.get("type") == "text"
    ]
    if result.get("isError"):
        # The board layer answers with isError instead of a JSON-RPC error. Pass its words
        # through unchanged: they say why (no board nearby, mirroring off, phone locked).
        raise _PhoneError("unavailable", "；".join(t for t in texts if t) or "手机代理返回错误")
    result["_texts"] = texts
    return result, url

def _status(config: dict[str, Any] | None, http_post: HttpPost | None) -> ConnectorResult:
    result, url = _call(config, "device_info", {}, http_post)
    text = " ".join(result.get("_texts") or []).strip()
    data: dict[str, Any] = {"raw": text}
    # device_info ships a JSON blob as text; surface it as data when it parses, and keep the
    # text otherwise rather than inventing fields.
    try:
        parsed = json.loads(text)
    except ValueError:
        parsed = None
    if isinstance(parsed, dict):
        # A daemon that has just started answers before it has a board, with a dict that
        # carries none of these. Reporting success there would tell CGOS the phone is fine
        # when nothing has connected yet.
        if not BOARD_FIELDS & parsed.keys():
            raise _PhoneError(
                "unavailable",
                "板子还没连上（daemon 刚启动通常需要几秒）；稍后重试，别把它当成正常状态",
            )
        data = parsed
        data["raw"] = text
    return success(CONNECTOR, data=data, source_url=url)

def _screenshot(config: dict[str, Any] | None, http_post: HttpPost | None) -> ConnectorResult:
    result, url = _call(config, "screenshot", {}, http_post)
    image = next(
        (item for item in (result.get("content") or []) if isinstance(item, dict) and item.get("type") == "image"),
        None,
    )
    if image is None or not image.get("data"):
        raise _PhoneError("invalid_response", "手机代理没有返回图像；不拿一张空图当成屏幕")
    import base64

    try:
        raw = base64.b64decode(image["data"])
    except (ValueError, TypeError) as exc:
        raise _PhoneError("invalid_response", f"图像数据无法解码：{exc}") from exc
    if len(raw) > MAX_IMAGE_BYTES:
        raise _PhoneError("invalid_response", f"截图过大（{len(raw)} 字节），拒绝返回")

    text = " ".join(result.get("_texts") or []).strip()
    data = {
        "mime_type": image.get("mimeType") or "image/png",
        "bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "note": text,
        # The caller decides whether to keep it; a stale frame is labelled as stale by the
        # board tool itself (its text starts with "STALE:").
        "stale": text.startswith("STALE:"),
        "image_base64": image["data"],
    }
    return success(CONNECTOR, data=data, source_url=url)

_OPS = {"status": _status, "screenshot": _screenshot}

def fetch_phone(
    params: dict[str, Any],
    *,
    http_get: Any = None,  # unused: this connector speaks JSON-RPC over POST
    http_post: HttpPost | None = None,
    config: dict[str, Any] | None = None,
) -> ConnectorResult:
    """``op`` selects the view: ``status`` (default) or ``screenshot``."""
    op = str((params or {}).get("op") or "status")
    handler = _OPS.get(op)
    if handler is None:
        return failure(
            CONNECTOR, error_kind="bad_request", message=f"未知操作：{op}；可用：{'、'.join(_OPS)}"
        )
    try:
        return handler(config, http_post)
    except _PhoneError as exc:
        return failure(CONNECTOR, error_kind=exc.kind, message=exc.message)
