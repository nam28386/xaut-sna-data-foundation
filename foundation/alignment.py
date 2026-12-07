"""Closed public M1 observations and backward alignment on a local receive clock."""

from bisect import bisect_right
from collections import defaultdict
from decimal import Decimal


MINUTE_NS = 60_000_000_000


def publication_fresh_at(published_ns, received_ns, anchor_ns, *, max_lag_ns, clock_uncertainty_ns):
    """Mask missing, implausibly forward or delayed source publication clocks."""
    if max_lag_ns < 0 or clock_uncertainty_ns < 0:
        raise ValueError("Invalid publication-lag limits")
    return (published_ns is not None and received_ns <= anchor_ns
            and published_ns - received_ns <= clock_uncertainty_ns
            and anchor_ns - published_ns <= max_lag_ns)


def closed_minutes(message, *, protocol, symbol, raw_ref, instrument_key, receive_ns, safety_ns):
    """Decode closed candles as observed by this collector, with a clock guard."""
    if safety_ns < 0:
        raise ValueError("Negative closure guard")
    if protocol == "bybit":
        result = message.get("result", {})
        if message.get("retCode") != 0 or result.get("symbol") != symbol or result.get("category") != "linear":
            raise ValueError("Unexpected Bybit candle identity")
        native = result["list"]
    elif protocol == "binance_usdm" and isinstance(message, list):
        native = message
    else:
        raise ValueError("Unexpected candle protocol or payload")
    for line, row in enumerate(native, 1):
        if len(row) != (7 if protocol == "bybit" else 12):
            raise ValueError("Unexpected candle row layout")
        start = int(row[0]) * 1_000_000
        end = start + MINUTE_NS
        if start % MINUTE_NS or (protocol == "binance_usdm" and end != (int(row[6]) + 1) * 1_000_000):
            raise ValueError("Bad native minute bounds")
        if end > receive_ns - safety_ns:
            continue
        opening, high, low, close, volume = map(Decimal, row[1:6])
        if not 0 < low <= min(opening, close) <= max(opening, close) <= high or volume < 0:
            raise ValueError("Invalid candle values")
        yield {
            "raw_ref": raw_ref, "csv_line": line, "archive_sha256": None, "instrument_key": instrument_key,
            "timestamp_unit": "ms", "event_ts_ns": start, "receive_ts_ns": receive_ns,
            "available_ts_ns": None, "native_quantity_unit": "XAUT", "end_ts_ns": end, "interval": "1m",
            "is_final": True, "open": opening, "high": high, "low": low, "close": close, "volume": volume,
            "trade_count": int(row[8]) if protocol == "binance_usdm" else None,
            "trade_source": f"{protocol}_native_closed_rest",
        }


def tapes_by_minute(trades):
    """Build trade-derived OHLCV for comparison, leaving original timestamps intact."""
    groups = defaultdict(list)
    for trade in trades:
        event = trade["event_ts_ns"]
        groups[trade["instrument_key"], event // MINUTE_NS * MINUTE_NS].append(trade)
    for identity, entries in groups.items():
        entries.sort(key=lambda t: (t["event_ts_ns"], t["receive_ts_ns"]))
        prices = [trade["price"] for trade in entries]
        yield identity, (prices[0], max(prices), min(prices), prices[-1],
                         sum((trade["quantity"] for trade in entries), Decimal(0)))


class BackwardAsOf:
    """Lookup on one already verified instrument scope and one clock."""

    def __init__(self, rows, *, clock, instrument_key):
        rows = list(rows)
        if any(row["instrument_key"] != instrument_key for row in rows):
            raise ValueError("Cannot align different instrument identities in one stream")
        self.rows = sorted(rows, key=lambda row: row[clock])
        self.stamps = [row[clock] for row in self.rows]

    def at(self, anchor_ns, *, max_age_ns):
        if max_age_ns < 0:
            raise ValueError("Negative staleness threshold")
        pos = bisect_right(self.stamps, anchor_ns) - 1
        if pos < 0 or anchor_ns - self.stamps[pos] > max_age_ns:
            return None
        return self.rows[pos]
