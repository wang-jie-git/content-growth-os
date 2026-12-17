"""Read-only adapters: weather and FX.

Both use keyless public endpoints so a deployment can try them without a signup, and both
validate the response shape before trusting it. A provider that returns 200 with an
unexpected body counts as ``invalid_response``, never as empty data — "no reading" and
"a reading of zero" must stay distinguishable.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import httpx

from app.domains.connectors.result import ConnectorResult, failure, success

HTTP_TIMEOUT_SECONDS = 8.0
# Injectable so tests never touch the network and so a deployment can swap the provider.
HttpGet = Callable[[str], dict[str, Any]]

def _default_get(url: str) -> dict[str, Any]:
    resp = httpx.get(url, timeout=HTTP_TIMEOUT_SECONDS)
    resp.raise_for_status()
    return resp.json()

def fetch_weather(params: dict[str, Any], *, http_get: HttpGet | None = None) -> ConnectorResult:
    """Current conditions for a coordinate, via Open-Meteo (no API key)."""
    lat = params.get("latitude")
    lon = params.get("longitude")
    if not isinstance(lat, (int, float)) or not isinstance(lon, (int, float)):
        return failure(
            "weather",
            error_kind="bad_request",
            message="需要 latitude / longitude（数字）；不提供坐标就不猜城市",
        )
    url = (
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={lat}&longitude={lon}&current=temperature_2m,relative_humidity_2m,weather_code"
    )
    try:
        payload = (http_get or _default_get)(url)
    except httpx.HTTPError as exc:
        return failure("weather", error_kind="unavailable", message=f"天气源不可用：{exc}")
    except ValueError as exc:  # includes JSON decode errors
        return failure("weather", error_kind="invalid_response", message=f"天气源返回无法解析：{exc}")

    current = payload.get("current") if isinstance(payload, dict) else None
    if not isinstance(current, dict) or current.get("temperature_2m") is None:
        return failure(
            "weather",
            error_kind="invalid_response",
            message="天气源未返回当前温度；不把它当成 0 度",
        )
    return success(
        "weather",
        data={
            "latitude": payload.get("latitude", lat),
            "longitude": payload.get("longitude", lon),
            "temperature_c": current.get("temperature_2m"),
            "humidity_pct": current.get("relative_humidity_2m"),
            "weather_code": current.get("weather_code"),
            "observed_at": current.get("time"),
            "timezone": payload.get("timezone"),
        },
        source_url=url,
    )

# A typo guard, not a full ISO-4217 table: it stops "RMB"-style guesses from becoming
# network calls. Anything absent here is reported as a bad request, not fetched blindly.
COMMON_CURRENCIES = frozenset(
    {"CNY", "USD", "EUR", "JPY", "GBP", "HKD", "TWD", "KRW", "SGD", "AUD", "CAD", "CHF", "THB", "MYR", "RUB"}
)

def fetch_fx_rates(params: dict[str, Any], *, http_get: HttpGet | None = None) -> ConnectorResult:
    """Latest rates for a base currency, via open.er-api.com (no API key)."""
    base = str(params.get("base") or "CNY").upper()
    if base not in COMMON_CURRENCIES:
        return failure(
            "fx_rates",
            error_kind="bad_request",
            message=f"base 必须是受支持的货币代码（如 CNY / USD / EUR）；收到 {base}",
        )
    url = f"https://open.er-api.com/v6/latest/{base}"
    try:
        payload = (http_get or _default_get)(url)
    except httpx.HTTPError as exc:
        return failure("fx_rates", error_kind="unavailable", message=f"汇率源不可用：{exc}")
    except ValueError as exc:
        return failure("fx_rates", error_kind="invalid_response", message=f"汇率源返回无法解析：{exc}")

    rates = payload.get("rates") if isinstance(payload, dict) else None
    if not isinstance(rates, dict) or not rates:
        return failure("fx_rates", error_kind="invalid_response", message="汇率源未返回 rates；不填 1.0 冒充")
    return success(
        "fx_rates",
        data={
            "base": payload.get("base_code", base),
            "rates": rates,
            "provider_updated_at": payload.get("time_last_update_utc"),
        },
        source_url=url,
    )

ADAPTERS: dict[str, Callable[..., ConnectorResult]] = {
    "weather": fetch_weather,
    "fx_rates": fetch_fx_rates,
}
