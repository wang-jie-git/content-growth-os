"""Feed a connector reading into an Agent's context, honestly.

Agents receive sections via ``ContextBuilder.build(extra=...)``. This module produces
those entries so a reading arrives with its source URL and fetch time attached, and so a
failed reading arrives as an explicit ``absent`` section instead of a gap the model might
fill in from imagination.
"""

from __future__ import annotations

from typing import Any

from app.domains.connectors import runner
from app.domains.connectors.adapters import HttpGet

# Section key -> connector key. Section keys are what the prompt sees.
CONNECTOR_SECTIONS: dict[str, str] = {
    "weather": "weather",
    "fx_rates": "fx_rates",
}

def as_context(
    workspace: Any,
    connector: str,
    params: dict[str, Any] | None = None,
    *,
    http_get: HttpGet | None = None,
) -> dict[str, Any]:
    """Return ``{section_key: payload}`` ready for ``extra``.

    On success the payload carries ``source_url`` and ``fetched_at`` so the model can cite
    it. On failure it carries ``unavailable`` plus the reason, and deliberately **no**
    value field — there is nothing to quote, so nothing can be invented.
    """
    result = runner.run(workspace, connector, params or {}, http_get=http_get)
    key = connector
    if result.ok:
        return {
            key: {
                **result.data,
                "source_url": result.source_url,
                "fetched_at": result.fetched_at,
            }
        }
    return {
        key: {
            "unavailable": True,
            "error_kind": result.error_kind,
            "reason": result.message,
        }
    }
