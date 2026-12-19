"""Publishing readiness (blueprint §11.17 Publishing Readiness Agent).

This is a **deterministic** check, not an LLM opinion. The blueprint's agent "returns
readiness checklist and blockers" and "records no fabricated success" — a pure function
does that better than a model: it cannot hallucinate a pass.

V1 has no publishing API. Nothing here posts anything.
"""

from __future__ import annotations

from typing import Any

REQUIRED_SCRIPT_FIELDS = ("title", "hook", "caption", "cta")


def evaluate(
    *,
    content: Any,
    script: dict[str, Any] | None,
    plan_status: str | None,
    assets: list[dict[str, Any]],
    approved: bool,
    platform: str,
    platform_copy: dict[str, Any] | None = None,
    connector: dict[str, Any] | None = None,
) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []

    def add(key: str, label: str, ok: bool, detail: str, blocking: bool = True) -> None:
        checks.append({"key": key, "label": label, "ok": ok, "detail": detail, "blocking": blocking})

    missing_fields = [f for f in REQUIRED_SCRIPT_FIELDS if not str((script or {}).get(f) or "").strip()]
    add(
        "script_fields",
        "脚本要素完整（标题/钩子/文案/行动号召）",
        not missing_fields,
        "齐全" if not missing_fields else f"缺少：{'、'.join(missing_fields)}",
    )

    sections = (script or {}).get("script_sections") or []
    add(
        "script_sections",
        "有可执行的分段脚本",
        len(sections) >= 2,
        f"{len(sections)} 段" if sections else "没有分段",
    )

    placeholders = [p for p in _placeholders(script or {})]
    add(
        "placeholders",
        "没有未填的事实占位符",
        not placeholders,
        "无占位符" if not placeholders else f"待补：{'、'.join(placeholders[:3])}",
    )

    add(
        "approval",
        "内容已通过审核",
        approved,
        "已批准" if approved else f"当前状态：{content.status}",
    )

    content_type = str(getattr(content, "content_type", "short_video") or "short_video")
    timed_video = content_type in ("short_video", "live_outline")
    production_label = "拍摄方案已完成" if timed_video else "制作方案已完成"
    production_detail_prefix = "拍摄方案" if timed_video else "制作方案"
    add(
        "production",
        production_label,
        plan_status == "completed",
        f"{production_detail_prefix}：{plan_status or '不存在'}",
    )

    has_media = any(a.get("asset_type") in ("image", "video") for a in assets)
    add("assets", "至少有一个视频或图片素材", has_media, f"{len(assets)} 个素材")

    cover = any("cover" in (a.get("tags") or []) or "封面" in (a.get("tags") or []) for a in assets)
    add("cover", "有封面素材", cover, "已上传" if cover else "未上传封面", blocking=False)

    add(
        "platform",
        "发布平台已确认",
        bool(platform),
        platform or "未设置平台",
    )

    has_platform_copy = bool(
        platform_copy
        and (str(platform_copy.get("title") or "").strip() or str(platform_copy.get("caption") or "").strip())
    )
    add(
        "platform_copy",
        "目标平台发布格式已生成并确认",
        has_platform_copy,
        (
            f"已生成（任务 {platform_copy.get('task_id')}）"
            if has_platform_copy
            else "尚未生成平台标题/正文；请先运行「平台格式与发布检查」并经人工批准"
        ),
    )

    connector_configured = bool(connector and connector.get("configured"))
    connector_id = str((connector or {}).get("id") or "") or None
    add(
        "connector",
        "发布连接器已配置",
        connector_configured,
        connector_id or f"{platform or '当前平台'} 未配置，只能演练或人工登记",
        blocking=False,
    )

    blockers = [c["label"] + "：" + c["detail"] for c in checks if c["blocking"] and not c["ok"]]
    warnings = [c["label"] + "：" + c["detail"] for c in checks if not c["blocking"] and not c["ok"]]
    return {
        "ready": not blockers,
        "checks": checks,
        "blockers": blockers,
        "warnings": warnings,
        # explicit so no caller can mistake "ready" for "published"
        "publishing_supported": False,
        "platform": platform,
        "connector_configured": connector_configured,
        "connector_id": connector_id,
        "platform_copy": platform_copy,
        "note": (
            "这些检查只说明内容具备发布条件，不代表已发布。"
            "自动发布需先提交申请并通过审批；"
            + (
                f"当前平台 {platform} 还没有连接器，真实发布会被拦截并明确告知内容没有发出。"
                if not connector_configured
                else f"当前平台 {platform} 的连接器已登记，但执行仍须人工批准；批准前不会发出。"
            )
            + "实际发布后请回填链接。"
        ),
    }


def _placeholders(script: dict[str, Any]) -> list[str]:
    import re

    text = " ".join(
        [
            str(script.get("voiceover") or ""),
            str(script.get("caption") or ""),
            *[str(s.get("voiceover") or "") for s in script.get("script_sections") or []],
        ]
    )
    return re.findall(r"⟦[^⟧]{1,80}⟧", text)
