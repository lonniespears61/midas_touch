"""Read-only Webull OpenAPI historical-bar adapter for Mr. Jones."""

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path

SANDBOX_ENDPOINT = "api.sandbox.webull.com"
PRODUCTION_ENDPOINT = "api.webull.com"


def _iso_utc(value):
    """Normalize Webull ISO-8601 or Unix timestamps to an ISO UTC string."""
    if isinstance(value, (int, float)):
        seconds = value / 1000 if value > 10_000_000_000 else value
        return datetime.fromtimestamp(seconds, tz=timezone.utc).isoformat()
    text = str(value).strip()
    if text.isdigit():
        return _iso_utc(int(text))
    parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).isoformat()


def history_group(response, symbol):
    """Select the requested symbol's bar group and feed metadata."""
    container = response
    if isinstance(response, dict) and "symbol" not in response:
        groups = response.get("result")
        if isinstance(groups, list) and any(isinstance(g, dict) and "result" in g for g in groups):
            container = groups
    if isinstance(container, list):
        matches = [item for item in container if isinstance(item, dict) and str(item.get("symbol", "")).upper() == symbol.upper()]
        if len(matches) != 1:
            raise ValueError("Webull response must contain exactly one matching symbol")
        container = matches[0]
    if not isinstance(container, dict) or not isinstance(container.get("result"), list):
        raise ValueError("Webull response is missing its result bar list")
    if "symbol" in container and str(container["symbol"]).upper() != symbol.upper():
        raise ValueError("Webull response symbol does not match requested symbol")
    return container

def normalize_history_response(response, symbol, regular_hours_only=True):
    """Convert a Webull stock/ETF history response into Jones OHLCV input."""
    container = history_group(response, symbol)
    candles = []
    for row in container["result"]:
        if regular_hours_only and row.get("trading_sessions") not in (None, "RTH"):
            continue
        required = ("time", "open", "high", "low", "close", "volume")
        if any(field not in row for field in required):
            raise ValueError("Webull bar is missing a required OHLCV field")
        candles.append({
            "timestamp": _iso_utc(row["time"]),
            "open": float(row["open"]),
            "high": float(row["high"]),
            "low": float(row["low"]),
            "close": float(row["close"]),
            "volume": float(row["volume"]),
        })

    candles.sort(key=lambda candle: candle["timestamp"])
    if not candles:
        raise ValueError("Webull returned no usable regular-session bars")
    if len({candle["timestamp"] for candle in candles}) != len(candles):
        raise ValueError("Webull returned duplicate bar timestamps")
    return candles


def fetch_history(symbol, app_key, app_secret, endpoint=SANDBOX_ENDPOINT, category="US_ETF"):
    """Fetch one-minute bars through Webull's official SDK; never places trades."""
    try:
        from webull.core.client import ApiClient
        from webull.data.common.timespan import Timespan
        from webull.data.data_client import DataClient
    except ImportError as exc:
        raise RuntimeError(
            "Install the official SDK: pip install webull-openapi-python-sdk"
        ) from exc

    api_client = ApiClient(app_key, app_secret, "us")
    api_client.add_endpoint("us", endpoint)
    client = DataClient(api_client)
    response = client.market_data.get_history_bar(symbol.upper(), category, Timespan.M1.name)
    if response.status_code != 200:
        raise RuntimeError(f"Webull history request failed with HTTP {response.status_code}")
    return normalize_history_response(response.json(), symbol)


def build_payload(symbol, candles, endpoint):
    sandbox = endpoint == SANDBOX_ENDPOINT
    warnings = []
    if sandbox:
        warnings.append("Webull sandbox data may be delayed or synthetic; it is not proof of live-feed readiness.")
    return {
        "symbol": symbol.upper(),
        "candles": candles,
        "market_status": "unknown",
        "source": f"Webull OpenAPI {'sandbox' if sandbox else 'production'} one-minute bars",
        "source_delay_seconds": None,
        "implied_volatility": None,
        "warnings": warnings,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--symbol", default="SPY")
    parser.add_argument("--category", default="US_ETF", choices=("US_ETF", "US_STOCK"))
    parser.add_argument("--endpoint", default=SANDBOX_ENDPOINT,
                        choices=(SANDBOX_ENDPOINT, PRODUCTION_ENDPOINT))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    app_key = os.environ.get("WEBULL_APP_KEY")
    app_secret = os.environ.get("WEBULL_APP_SECRET")
    if not app_key or not app_secret:
        raise SystemExit("WEBULL_APP_KEY and WEBULL_APP_SECRET are required")

    candles = fetch_history(args.symbol, app_key, app_secret, args.endpoint, args.category)
    payload = build_payload(args.symbol, candles, args.endpoint)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"Webull Jones input: {args.output}")


if __name__ == "__main__":
    main()
