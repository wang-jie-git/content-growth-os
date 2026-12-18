"""Read-only connector for the Smart Foreign Trade Workbench MCP endpoint.

CGOS may inspect Workbench state, list/preview skills and run an approved skill. It must
never dispatch a task, propose an action or install a skill: those paths change business
state outside CGOS's approval boundary. The allowlist is enforced before any request is
sent, so a forbidden tool cannot even probe the endpoint.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import httpx

from app.domains.connectors.registry import DEFAULT_WORKBENCH_URL
from app.domains.connectors.result import ConnectorResult, failure, success

CONNECTOR = "smart_trade_workbench"
HTTP_TIMEOUT_SECONDS = 20.0
ALLOWED_TOOLS = frozenset({"wb_state", "wb_skills_list", "wb_skill_preview", "wb_skill_run"})
FORBIDDEN_TOOLS = frozenset({"dispatch_task", "propose_action", "wb_skill_install", "*"})

HttpPost = Callable[[str, dict[str, Any], dict[str, str]], Any]


class _WorkbenchError(Exception):
    def __init__(self, kind: str, message: str) -> None:
        super().__init__(message)
        self.kind = kind
        self.message = message


def _default_post(url: str, body: dict[str, Any], headers: dict[str, str]) -> Any:
    try:
        resp = httpx.post(url, json=body, headers=headers, timeout=HTTP_TIMEOUT_SECONDS)
    except httpx.HTTPError as exc:
        raise _WorkbenchError("unavailable", f"智能外贸工作台不可用：{exc}") from exc
    if resp.status_code in (401, 403):
        raise _WorkbenchError("bad_request", f"智能外贸工作台拒绝了 MCP token（HTTP {resp.status_code}）")
    if resp.status_code != 200:
        raise _WorkbenchError("unavailable", f"智能外贸工作台返回 HTTP {resp.status_code}")
    try:
        return resp.json()
    except ValueError as exc:
        raise _WorkbenchError("invalid_response", f"智能外贸工作台返回的不是 JSON：{exc}") from exc


def _endpoint(config: dict[str, Any] | None) -> str:
    base = (config or {}).get("base_url")
    return base.strip() if isinstance(base, str) and base.strip() else DEFAULT_WORKBENCH_URL


def _text_result(payload: dict[str, Any], url: str) -> ConnectorResult:
    result = payload.get("result")
    if not isinstance(result, dict):
        raise _WorkbenchError("invalid_response", "智能外贸工作台没有返回 result")
    if payload.get("error"):
        error = payload["error"] if isinstance(payload["error"], dict) else {"message": payload["error"]}
        raise _WorkbenchError("unavailable", f"智能外贸工作台报错：{error.get('message') or error}")
    texts = [
        str(item.get("text", ""))
        for item in (result.get("content") or [])
        if isinstance(item, dict) and item.get("type") == "text"
    ]
    text = "\n".join(t for t in texts if t).strip()
    if result.get("isError"):
        raise _WorkbenchError("unavailable", text or "智能外贸工作台返回错误")
    data: dict[str, Any] = {"raw": text}
    if text:
        try:
            parsed = json.loads(text)
        except ValueError:
            parsed = None
        if isinstance(parsed, dict):
            data = parsed
            data["raw"] = text
        elif isinstance(parsed, list):
            data = {"items": parsed, "raw": text}
    return success(CONNECTOR, data=data, source_url=url)


def fetch_workbench(
    params: dict[str, Any],
    *,
    http_get: Any = None,  # unused: this connector speaks JSON-RPC over POST
    http_post: HttpPost | None = None,
    config: dict[str, Any] | None = None,
) -> ConnectorResult:
    """Call one allowlisted Workbench MCP tool via ``params.tool``."""
    tool = str((params or {}).get("tool") or "wb_state").strip()
    if tool in FORBIDDEN_TOOLS or tool not in ALLOWED_TOOLS:
        return failure(
            CONNECTOR,
            error_kind="bad_request",
            message=f"工具 {tool} 不在只读白名单内；允许：{', '.join(sorted(ALLOWED_TOOLS))}",
        )
    token = (config or {}).get("api_key")
    if not isinstance(token, str) or not token.strip():
        return failure(
            CONNECTOR,
            error_kind="bad_request",
            message="缺少智能外贸工作台 MCP token；请在连接器中配置 API Key",
        )
    arguments = (params or {}).get("arguments") or {}
    if not isinstance(arguments, dict):
        return failure(CONNECTOR, error_kind="bad_request", message="arguments 必须是对象")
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
        if not isinstance(payload, dict):
            raise _WorkbenchError("invalid_response", "智能外贸工作台返回的结构不是 JSON 对象")
        if payload.get("error"):
            error = payload["error"] if isinstance(payload["error"], dict) else {"message": payload["error"]}
            raise _WorkbenchError("unavailable", f"智能外贸工作台报错：{error.get('message') or error}")
        return _text_result(payload, url)
    except _WorkbenchError as exc:
        return failure(CONNECTOR, error_kind=exc.kind, message=exc.message)
    except httpx.HTTPError as exc:
        return failure(CONNECTOR, error_kind="unavailable", message=f"智能外贸工作台不可用：{exc}")
