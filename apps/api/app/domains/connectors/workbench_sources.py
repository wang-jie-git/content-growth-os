"""Preview Workbench product lines and content strategies as CGOS brand sources.

This module is intentionally read-only and side-effect free. It never writes a Brand,
creates a Brand DNA draft or calls a Workbench mutation tool. The response is a preview
that a human can review; Workbench remains the source of truth for its own rows.
"""

from __future__ import annotations

import json
from typing import Any

from app.domains.connectors import runner
from app.domains.connectors.workbench import CONNECTOR

SOURCE = "smart_trade_workbench"
_WORKBENCH_KEYS = (
    "product",
    "product_sku",
    "product_media",
    "content_strategy",
    "content_piece",
    "content_external_ref",
)


def _rows(data: dict[str, Any], key: str) -> list[dict[str, Any]]:
    value = data.get(key)
    if not isinstance(value, list):
        return []
    return [row for row in value if isinstance(row, dict)]


def _text(value: Any, *, limit: int = 240) -> str | None:
    if not isinstance(value, str):
        return None
    cleaned = " ".join(value.split()).strip()
    if not cleaned:
        return None
    return cleaned[:limit]


def _json_value(value: Any) -> Any:
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            return value
    return value


def _external_refs(data: dict[str, Any], workspace_id: str) -> dict[str, dict[str, Any]]:
    refs: dict[str, dict[str, Any]] = {}
    for row in _rows(data, "content_external_ref"):
        if str(row.get("cgos_workspace_id") or "") != workspace_id:
            continue
        local_id = _text(row.get("local_id"), limit=200)
        if not local_id:
            continue
        local_type = _text(row.get("local_type"), limit=40) or "unknown"
        refs[f"{local_type}:{local_id}"] = {
            "local_type": local_type,
            "local_id": local_id,
            "synced_at": row.get("synced_at"),
        }
    return refs


def _strategy_view(
    row: dict[str, Any],
    *,
    products_by_id: dict[str, dict[str, Any]],
    refs: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    row_id = _text(row.get("id"), limit=200)
    ref_map = refs.get(f"content_strategy:{row_id}") if row_id else None
    return {
        "id": row_id,
        "brand_name": _text(row.get("brand_name")),
        "market": _text(row.get("market"), limit=80),
        "lang": _text(row.get("lang"), limit=40),
        "audience": _json_value(row.get("audience_json")),
        "message": _text(row.get("message"), limit=500),
        "channels": _json_value(row.get("channels_json")),
        "status": _text(row.get("status"), limit=40),
        "product_id": _text(row.get("product_id"), limit=200),
        "product_name": (_text((products_by_id.get(str(row.get("product_id") or "")) or {}).get("name"))),
        "existing_cgos_ref": ref_map,
    }


def _candidate_view(
    *,
    key: str,
    brand: str,
    industry: str | None,
    description: str | None,
    website: str | None,
    source_ids: list[str],
    products: list[dict[str, Any]],
    strategies: list[dict[str, Any]],
) -> dict[str, Any]:
    """Return only human-reviewable source fields; never invent missing values."""
    return {
        "key": key,
        "brand": brand,
        "industry": industry,
        "description": description,
        "website": website,
        "source_ids": source_ids,
        "products": products,
        "strategies": strategies,
        "existing_cgos_refs": [s["existing_cgos_ref"] for s in strategies if s.get("existing_cgos_ref")],
        "requires_human_confirmation": True,
        "source": SOURCE,
    }


def build_brand_candidate_preview(
    data: dict[str, Any],
    *,
    workspace_id: str,
    source_url: str | None,
    fetched_at: str | None,
) -> dict[str, Any]:
    """Group Workbench product/content rows into reviewable candidate brands.

    A product line maps to a brand candidate by its ``product.brand``. Product rows
    without a brand are grouped by their own name rather than silently inventing a brand
    identity. Strategies with a ``brand_name`` but no product remain visible as content
    candidates. Only exact source values are copied into candidate fields.
    """
    products = _rows(data, "product")
    strategies = _rows(data, "content_strategy")
    refs = _external_refs(data, workspace_id)
    products_by_id = {str(p.get("id")): p for p in products if p.get("id")}

    groups: dict[str, dict[str, Any]] = {}
    product_group_key: dict[str, str] = {}

    for product in products:
        product_id = _text(product.get("id"), limit=200)
        if not product_id:
            continue
        brand = _text(product.get("brand"), limit=160)
        fallback_name = _text(product.get("name"), limit=160)
        if brand:
            group_key = f"brand:{brand.casefold()}"
            display_brand = brand
        elif fallback_name:
            group_key = f"product:{product_id}"
            display_brand = fallback_name
        else:
            continue
        product_group_key[product_id] = group_key
        group = groups.setdefault(
            group_key,
            {
                "brand": display_brand,
                "industry": _text(product.get("category"), limit=120),
                "description": _text(product.get("description"), limit=500),
                "website": None,
                "source_ids": [],
                "products": [],
                "strategies": [],
            },
        )
        if not group["industry"]:
            group["industry"] = _text(product.get("category"), limit=120)
        if not group["description"]:
            group["description"] = _text(product.get("description"), limit=500)
        group["source_ids"].append(f"product:{product_id}")
        group["products"].append(
            {
                "id": product_id,
                "name": _text(product.get("name"), limit=160),
                "category": _text(product.get("category"), limit=120),
                "brand": brand,
                "status": _text(product.get("status"), limit=40),
            }
        )

    for strategy in strategies:
        row_id = _text(strategy.get("id"), limit=200)
        if not row_id:
            continue
        product_id = _text(strategy.get("product_id"), limit=200)
        group_key = product_group_key.get(product_id or "")
        brand_name = _text(strategy.get("brand_name"), limit=160)
        if not group_key and brand_name:
            group_key = f"brand:{brand_name.casefold()}"
        if not group_key:
            group_key = f"strategy:{row_id}"
        group = groups.setdefault(
            group_key,
            {
                "brand": brand_name or f"未命名内容策略 {row_id}",
                "industry": None,
                "description": None,
                "website": None,
                "source_ids": [],
                "products": [],
                "strategies": [],
            },
        )
        if brand_name and group["brand"].startswith("未命名内容策略"):
            group["brand"] = brand_name
        group["source_ids"].append(f"content_strategy:{row_id}")
        group["strategies"].append(
            _strategy_view(strategy, products_by_id=products_by_id, refs=refs)
        )

    candidates = []
    for group in groups.values():
        candidates.append(
            _candidate_view(
                key=group["brand"].casefold(),
                brand=group["brand"],
                industry=group["industry"],
                description=group["description"],
                website=group["website"],
                source_ids=group["source_ids"],
                products=group["products"],
                strategies=group["strategies"],
            )
        )
    candidates.sort(key=lambda item: (item["brand"].casefold(), item["key"]))
    return {
        "ok": True,
        "connector": CONNECTOR,
        "source": SOURCE,
        "source_url": source_url,
        "fetched_at": fetched_at,
        "read_only": True,
        "requires_human_confirmation": True,
        "candidates": candidates,
        "summary": {
            "products": len(products),
            "content_strategies": len(strategies),
            "candidate_brands": len(candidates),
        },
    }


def _workbench_path(source_url: str | None) -> str | None:
    """Best-effort human link; keep it display-safe and never echo credentials."""
    if not source_url:
        return None
    base = source_url.split("/api/mcp", 1)[0].rstrip("/")
    return f"{base}/" if base.startswith(("http://", "https://")) else None


def preview_brand_sources(
    workspace: Any,
    *,
    workspace_id: str,
    db: Any | None = None,
    http_post: Any | None = None,
) -> dict[str, Any]:
    """Run the guarded ``wb_state`` call and adapt it into a preview envelope."""
    result = runner.run(
        workspace,
        CONNECTOR,
        {"tool": "wb_state", "arguments": {}},
        http_post=http_post,
        db=db,
    )
    if not result.ok:
        return {
            "ok": False,
            "connector": CONNECTOR,
            "source": SOURCE,
            "error_kind": result.error_kind,
            "message": result.message,
            "read_only": True,
            "candidates": [],
            "summary": {"products": 0, "content_strategies": 0, "candidate_brands": 0},
        }
    preview = build_brand_candidate_preview(
        result.data,
        workspace_id=workspace_id,
        source_url=result.source_url,
        fetched_at=result.fetched_at,
    )
    preview["source"] = SOURCE
    preview["source_portal_url"] = _workbench_path(result.source_url)
    return preview


__all__ = ["SOURCE", "build_brand_candidate_preview", "preview_brand_sources"]
