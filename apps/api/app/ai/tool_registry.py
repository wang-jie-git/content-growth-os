"""Central tool registry + policy gate (blueprint §27.9).

Deny by default: a tool must be registered AND listed in the agent's
``allowed_tools``. Restricted-risk tools can never be executed by an Agent.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

from sqlalchemy.orm import Session

from app.core.errors import AgentToolDenied

Risk = Literal["read", "propose_write", "human_confirmed_write", "restricted"]


@dataclass(frozen=True)
class ToolSpec:
    key: str
    name: str
    description: str
    category: str
    risk: Risk
    version: str = "1.0.0"
    input_schema: dict[str, Any] | None = None
    output_schema: dict[str, Any] | None = None
    runner: Callable[..., Any] | None = None  # optional in-process implementation


# Tools whose only implementation requires an external provider being configured.
REQUIRES_PROVIDER: frozenset[str] = frozenset({"search_web"})


def unavailable_reason(tool_key: str) -> str | None:
    """Why a *registered* tool cannot actually be used right now (None = usable)."""
    if tool_key not in REQUIRES_PROVIDER:
        return None
    from app.ai.research import availability

    usable, reason = availability()
    return None if usable else reason


TOOLS: dict[str, ToolSpec] = {
    "read_workspace_summary": ToolSpec(
        key="read_workspace_summary",
        name="读取工作区摘要",
        description="返回当前工作区的名称、时区与品牌/项目计数（只读）。",
        category="workspace",
        risk="read",
    ),
    "read_brand_context": ToolSpec(
        key="read_brand_context",
        name="读取品牌上下文",
        description="返回指定品牌的当前已批准 DNA 摘要（只读，Phase 2 启用）。",
        category="brand",
        risk="read",
    ),
    "read_analytics": ToolSpec(
        key="read_analytics",
        name="读取指标",
        description="返回已记录的发布指标聚合（只读）。",
        category="analytics",
        risk="read",
    ),
    "search_web": ToolSpec(
        key="search_web",
        name="联网检索",
        description="需配置真实检索 provider 才可用；未配置时调用会被拒绝。",
        category="research",
        risk="read",
    ),
    # Connector tools. Registration authorises an Agent to ask; the reading itself is
    # produced by ``domains.connectors.runner`` and injected through the context builder,
    # so there is exactly one code path that can reach the outside world.
    "read_weather": ToolSpec(
        key="read_weather",
        name="读取天气",
        description="按经纬度读取当前天气；未启用时调用会被拒绝，不返回任何猜测值。",
        category="connector",
        risk="read",
        input_schema={
            "type": "object",
            "properties": {"latitude": {"type": "number"}, "longitude": {"type": "number"}},
            "required": ["latitude", "longitude"],
        },
    ),
    "read_fx_rates": ToolSpec(
        key="read_fx_rates",
        name="读取汇率",
        description="读取指定基准货币的最新汇率；未启用或参数非法时拒绝，不返回伪造汇率。",
        category="connector",
        risk="read",
        input_schema={
            "type": "object",
            "properties": {"base": {"type": "string", "description": "三位货币代码，如 CNY"}},
        },
    ),
    # The phone is reached through esp32agent serve; this tool only asks for its state.
    # Acting on the phone is deliberately absent: an Agent that could tap would be able to
    # do anything a finger can, with no approval step.
    "read_phone_status": ToolSpec(
        key="read_phone_status",
        name="读取手机代理状态",
        description="读取 ESP32 板子与手机的连接状态（是否镜像、画面是否冻结、是否忙碌）。未启用或不可达时拒绝，不猜测。",
        category="connector",
        risk="read",
        input_schema={"type": "object", "properties": {}},
    ),
    "create_artifact_proposal": ToolSpec(
        key="create_artifact_proposal",
        name="产出提案工件",
        description="创建待人工接受的工件提案（可逆写）。",
        category="artifact",
        risk="propose_write",
    ),
    "publish_content": ToolSpec(
        key="publish_content",
        name="发布内容",
        description="受限动作：V1 禁止 Agent 调用。",
        category="distribution",
        risk="restricted",
    ),
    "delete_entity": ToolSpec(
        key="delete_entity",
        name="删除实体",
        description="受限动作：V1 禁止 Agent 调用。",
        category="data",
        risk="restricted",
    ),
}


class ToolGate:
    def __init__(self, db: Session) -> None:
        self.db = db

    def check(self, *, agent_key: str, allowed_tools: tuple[str, ...], tool_key: str) -> ToolSpec:
        spec = TOOLS.get(tool_key)
        if spec is None:
            raise AgentToolDenied(f"工具未注册：{tool_key}", details={"tool": tool_key})
        if tool_key not in allowed_tools:
            raise AgentToolDenied(
                f"Agent {agent_key} 未被授权使用工具 {tool_key}",
                details={"agent": agent_key, "tool": tool_key},
            )
        if unavailable_reason(tool_key):
            raise AgentToolDenied(
                f"工具 {tool_key} 当前不可用：{unavailable_reason(tool_key)}",
                details={"tool": tool_key, "reason": "provider_unavailable"},
            )
        if spec.risk == "restricted":
            raise AgentToolDenied(f"受限工具 {tool_key} 不允许 Agent 调用", details={"tool": tool_key, "risk": spec.risk})
        return spec
