"""Workspace AI usage and cost attribution.

Token counts come from provider responses. Cost is only computed when the deployment
supplies an explicit price table for that exact model, so an unknown model is reported
as unpriced rather than as a free call. These values are observability evidence, not a
billing ledger and not an automatic budget gate.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from app.core.config import Settings, get_settings


@dataclass(frozen=True)
class ModelPrice:
    input_per_million: Decimal
    output_per_million: Decimal


def load_prices(settings: Settings | None = None) -> dict[str, ModelPrice]:
    s = settings or get_settings()
    raw = s.llm_pricing_json.strip()
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError("LLM_PRICING_JSON 不是合法 JSON") from exc
    if not isinstance(data, dict):
        raise ValueError("LLM_PRICING_JSON 必须是 {model: {input_per_million, output_per_million}}")
    prices: dict[str, ModelPrice] = {}
    for model, entry in data.items():
        if not isinstance(model, str) or not model:
            raise ValueError("LLM_PRICING_JSON 的模型名必须是非空字符串")
        if not isinstance(entry, dict):
            raise ValueError(f"LLM_PRICING_JSON[{model}] 必须是对象")
        try:
            inp = Decimal(str(entry["input_per_million"]))
            out = Decimal(str(entry["output_per_million"]))
        except (KeyError, InvalidOperation, TypeError) as exc:
            raise ValueError(f"LLM_PRICING_JSON[{model}] 缺少有效的 input/output_per_million") from exc
        if inp < 0 or out < 0:
            raise ValueError(f"LLM_PRICING_JSON[{model}] 价格不能为负")
        prices[model] = ModelPrice(inp, out)
    return prices


def cost_for(usage: Any, prices: dict[str, ModelPrice]) -> tuple[Decimal | None, Decimal | None]:
    """Return (input_cost, output_cost) for one usage row, or (None, None) when unpriced.

    ``model`` may include a provider prefix but not a different model name: exact-only
    matching avoids assigning one model's price to a newer, unverified model.
    """
    price = prices.get(usage.model)
    if price is None:
        return None, None
    prompt = usage.prompt_tokens
    completion = usage.completion_tokens
    if prompt is None and completion is None:
        return None, None
    input_cost = (Decimal(prompt or 0) / Decimal(1_000_000)) * price.input_per_million
    output_cost = (Decimal(completion or 0) / Decimal(1_000_000)) * price.output_per_million
    return input_cost, output_cost
