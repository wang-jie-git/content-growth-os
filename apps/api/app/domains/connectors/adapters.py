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

from app.domains.connectors.phone import fetch_phone
from app.domains.connectors.registry import DEFAULT_FX_URL, DEFAULT_WEATHER_URL
from app.domains.connectors.result import ConnectorResult, failure, success
from app.domains.connectors.workbench import fetch_workbench

HTTP_TIMEOUT_SECONDS = 8.0
# Injectable so tests never touch the network and so a deployment can swap the provider.
HttpGet = Callable[[str], dict[str, Any]]

def _default_get(url: str) -> dict[str, Any]:
    resp = httpx.get(url, timeout=HTTP_TIMEOUT_SECONDS)
    resp.raise_for_status()
    return resp.json()

GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"

# Connector config keys an adapter may read: the operator-supplied endpoint and key.
# Secrets are injected by the runner; adapters never read the database themselves.
ConnectorConfig = dict[str, Any]

def _endpoint(config: ConnectorConfig | None, default: str) -> str:
    base = (config or {}).get("base_url")
    return base.rstrip("/") if isinstance(base, str) and base.strip() else default

def fetch_weather(
    params: dict[str, Any],
    *,
    http_get: HttpGet | None = None,
    http_post: Any = None,  # unused: this adapter only issues GETs (uniform adapter signature)
    config: ConnectorConfig | None = None,
) -> ConnectorResult:
    """Current conditions for a coordinate, via Open-Meteo (no API key required)."""
    lat = params.get("latitude")
    lon = params.get("longitude")
    if not isinstance(lat, (int, float)) or not isinstance(lon, (int, float)):
        return failure(
            "weather",
            error_kind="bad_request",
            message="需要 latitude / longitude（数字）；不提供坐标就不猜城市",
        )
    fields = "current=temperature_2m,relative_humidity_2m,weather_code"
    url = f"{_endpoint(config, DEFAULT_WEATHER_URL)}?latitude={lat}&longitude={lon}&{fields}"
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

def fetch_fx_rates(
    params: dict[str, Any],
    *,
    http_get: HttpGet | None = None,
    http_post: Any = None,  # unused: this adapter only issues GETs (uniform adapter signature)
    config: ConnectorConfig | None = None,
) -> ConnectorResult:
    """Latest rates for a base currency, via open.er-api.com (no API key required)."""
    base = str(params.get("base") or "CNY").upper()
    if base not in COMMON_CURRENCIES:
        return failure(
            "fx_rates",
            error_kind="bad_request",
            message=f"base 必须是受支持的货币代码（如 CNY / USD / EUR）；收到 {base}",
        )
    url = f"{_endpoint(config, DEFAULT_FX_URL)}/{base}"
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

def geocode(query: str, *, http_get: HttpGet | None = None, count: int = 5) -> ConnectorResult:
    """City name to coordinates via Open-Meteo geocoding — no key, no browser permission.

    Returns candidates so the operator picks one, rather than silently guessing which
    "朝阳" was meant.
    """
    name = (query or "").strip()
    if not name:
        return failure("geocode", error_kind="bad_request", message="请给出城市名，例如「上海」或「Hangzhou」")
    url = f"{GEOCODE_URL}?name={name}&count={count}&language=zh&format=json"
    try:
        payload = (http_get or _default_get)(url)
    except httpx.HTTPError as exc:
        return failure("geocode", error_kind="unavailable", message=f"地理编码服务不可用：{exc}")
    except ValueError as exc:
        return failure("geocode", error_kind="invalid_response", message=f"地理编码返回无法解析：{exc}")

    results = payload.get("results") if isinstance(payload, dict) else None
    if not results:
        return failure("geocode", error_kind="invalid_response", message=f"没有找到「{name}」的坐标；不猜一个位置")
    return success(
        "geocode",
        data={
            "candidates": [
                {
                    "name": item.get("name"),
                    "country": item.get("country"),
                    "admin1": item.get("admin1"),
                    "latitude": item.get("latitude"),
                    "longitude": item.get("longitude"),
                    "timezone": item.get("timezone"),
                }
                for item in results
                if isinstance(item, dict)
            ]
        },
        source_url=url,
    )

# Days a forecast may cover. Open-Meteo caps free forecasts; staying inside 7 keeps the
# request cheap and the answer within the range people actually schedule shoots.
MAX_FORECAST_DAYS = 7

def fetch_weather_forecast(
    params: dict[str, Any],
    *,
    http_get: HttpGet | None = None,
    config: ConnectorConfig | None = None,
) -> ConnectorResult:
    """Daily forecast for a coordinate. Values are quoted as returned, never smoothed."""
    lat = params.get("latitude")
    lon = params.get("longitude")
    if not isinstance(lat, (int, float)) or not isinstance(lon, (int, float)):
        return failure(
            "weather_forecast",
            error_kind="bad_request",
            message="需要 latitude / longitude（数字）；不提供坐标就不猜城市",
        )
    days = params.get("days", MAX_FORECAST_DAYS)
    if not isinstance(days, int) or not 1 <= days <= MAX_FORECAST_DAYS:
        return failure(
            "weather_forecast",
            error_kind="bad_request",
            message=f"days 必须是 1–{MAX_FORECAST_DAYS} 的整数",
        )
    fields = (
        "daily=temperature_2m_max,temperature_2m_min,"
        "precipitation_probability_max,weather_code"
    )
    url = f"{_endpoint(config, DEFAULT_WEATHER_URL)}?latitude={lat}&longitude={lon}&{fields}&forecast_days={days}"
    try:
        payload = (http_get or _default_get)(url)
    except httpx.HTTPError as exc:
        return failure("weather_forecast", error_kind="unavailable", message=f"天气源不可用：{exc}")
    except ValueError as exc:
        return failure("weather_forecast", error_kind="invalid_response", message=f"天气源返回无法解析：{exc}")

    daily = payload.get("daily") if isinstance(payload, dict) else None
    dates = daily.get("time") if isinstance(daily, dict) else None
    if not isinstance(dates, list) or not dates:
        return failure(
            "weather_forecast",
            error_kind="invalid_response",
            message="天气源未返回逐日数据；不编造预报",
        )
    highs = daily.get("temperature_2m_max") or []
    lows = daily.get("temperature_2m_min") or []
    rains = daily.get("precipitation_probability_max") or []
    codes = daily.get("weather_code") or []
    out: list[dict[str, Any]] = []
    for index, date in enumerate(dates):
        out.append(
            {
                "date": date,
                "temp_max_c": highs[index] if index < len(highs) else None,
                "temp_min_c": lows[index] if index < len(lows) else None,
                "precip_probability_max": rains[index] if index < len(rains) else None,
                "weather_code": codes[index] if index < len(codes) else None,
            }
        )
    return success(
        "weather_forecast",
        data={"days": out, "timezone": payload.get("timezone")},
        source_url=url,
    )

ADAPTERS: dict[str, Callable[..., ConnectorResult]] = {
    "weather": fetch_weather,
    "fx_rates": fetch_fx_rates,
    # Imported here so the registry stays one dict. The phone speaks JSON-RPC over POST to
    # a locally running esp32agent serve, never Bluetooth from this process.
    "android_agent": fetch_phone,
    "smart_trade_workbench": fetch_workbench,
}
