"""Timestamped INR conversions with optional Twelve Data quotes."""

import os
from datetime import UTC, datetime, timedelta
from math import isfinite
from threading import Lock

import httpx

_lock = Lock()
_cache = {}


def latest(currency):
    now = datetime.now(UTC)
    with _lock:
        cached = _cache.get(currency)
        if cached and now - cached[0] < timedelta(minutes=1):
            return cached[1]
    key = os.getenv("TWELVE_DATA_API_KEY")
    if key:
        try:
            result = httpx.get(
                "https://api.twelvedata.com/exchange_rate",
                params={"symbol": f"INR/{currency}"},
                headers={"Authorization": f"apikey {key}"},
                timeout=3,
            )
            result.raise_for_status()
            data = result.json()
            timestamp = datetime.fromtimestamp(data["timestamp"], UTC)
            rate = float(data["rate"])
            if (
                isfinite(rate)
                and rate > 0
                and abs((now - timestamp).total_seconds()) <= 300
            ):
                quote = {
                    "rate": rate,
                    "as_of": timestamp.isoformat(),
                    "provider": "Twelve Data",
                }
                with _lock:
                    _cache[currency] = (now, quote)
                return quote
        except (
            httpx.HTTPError,
            ValueError,
            KeyError,
            TypeError,
            OverflowError,
            OSError,
        ):
            pass
    result = httpx.get(f"https://api.frankfurter.dev/v2/rate/INR/{currency}", timeout=5)
    result.raise_for_status()
    data = result.json()
    rate = float(data["rate"])
    if (
        data["quote"] != currency
        or data["base"] != "INR"
        or not isfinite(rate)
        or rate <= 0
    ):
        raise ValueError("Invalid rate")
    quote = {"rate": rate, "as_of": data["date"], "provider": "Frankfurter"}
    with _lock:
        _cache[currency] = (now, quote)
    return quote
