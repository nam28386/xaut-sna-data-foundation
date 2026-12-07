"""Closed public M1 observations and backward alignment on a local receive clock."""

from bisect import bisect_right
from collections import defaultdict
from decimal import Decimal
from urllib.parse import parse_qs, urlsplit


MINUTE_NS = 60_000_000_000


def publication_fresh_at(published_ns, received_ns, anchor_ns, *, max_lag_ns, clock_uncertainty_ns):
    """Mask missing, implausibly forward or delayed source publication clocks."""
    if max_lag_ns < 0 or clock_uncertainty_ns < 0:
        raise ValueError("Invalid publication-lag limits")
    return (published_ns is not None and received_ns <= anchor_ns
            and published_ns - received_ns <= clock_uncertainty_ns
            and anchor_ns - published_ns <= max_lag_ns)


def closed_minutes(message, *, protocol, symbol, raw_ref, instrument_key, receive_ns, safety_ns, request_url=None):
    """Decode closed candles as observed by this collector, with a clock guard."""
    if safety_ns < 0:
        raise ValueError("Negative closure guard")
    if protocol == "bybit":
        result = message.get("result", {})
        if message.get("retCode") != 0 or result.get("symbol") != symbol or result.get("category") != "linear":
            raise ValueError("Unexpected Bybit candle identity")
        native = result["list"]
    elif protocol == "binance_usdm" and isinstance(message, list):
        key_identity = instrument_key.split(":", 3)
        if symbol != "XAUTUSDT" or (len(key_identity) == 4 and (
                key_identity[:3] != ["binance", "perpetual", symbol] or request_url is None)):
            raise ValueError("Binance candle requires a bound request identity")
        if request_url is not None:
            url = urlsplit(request_url)
            params = parse_qs(url.query, keep_blank_values=True)
            if (url.scheme, url.netloc, url.path, params.get("symbol"), params.get("interval")) != (
                    "https", "fapi.binance.com", "/fapi/v1/klines", [symbol], ["1m"]):
                raise ValueError("Unexpected Binance candle request")
        native = message
    else:
        raise ValueError("Unexpected candle protocol or payload")
    for line, row in enumerate(native, 1):
        if len(row) != (7 if protocol == "bybit" else 12):
            raise ValueError("Unexpected candle row layout")
        start = int(row[0]) * 1_000_000
        end = start + MINUTE_NS
        if start < 0 or start % MINUTE_NS or (protocol == "binance_usdm" and end != (int(row[6]) + 1) * 1_000_000):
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
        if any("best_bid" in row or "stream_epoch" in row for row in rows):
            raise ValueError("Book observations require an epoch-aware BookAsOf")
        self.rows = sorted(rows, key=lambda row: row[clock])
        self.stamps = [row[clock] for row in self.rows]

    def at(self, anchor_ns, *, max_age_ns):
        if max_age_ns < 0:
            raise ValueError("Negative staleness threshold")
        pos = bisect_right(self.stamps, anchor_ns) - 1
        if pos < 0 or anchor_ns - self.stamps[pos] > max_age_ns:
            return None
        return self.rows[pos]


BOOK_RECENCY_NS = 500_000_000
PUBLICATION_LAG_NS = 1_500_000_000
CLOCK_UNCERTAINTY_NS = 700_000_000
BOOK_GAP_NS = 2_000_000_000


def valid_bbo(row):
    bid, ask, bid_size, ask_size = (row.get(name) for name in ("best_bid", "best_ask", "bid_size", "ask_size"))
    quotes = (bid, ask, bid_size, ask_size)
    return (all(isinstance(value, (Decimal, int)) and not isinstance(value, bool)
                and (not isinstance(value, Decimal) or value.is_finite()) and value > 0 for value in quotes)
            and bid < ask)


class BookAsOf:
    """Backward quote reads within validated, observed L2 segments on the collector clock."""

    def __init__(self, events, *, instrument_key):
        self.spans = []
        current = []
        epoch = previous = None
        for row in events:
            if row["instrument_key"] != instrument_key:
                raise ValueError("Cannot align different instrument identities in one stream")
            instant = row["input_ready_ts_ns"]
            if type(instant) is not int or instant < row["receive_ts_ns"] or (
                    previous is not None and instant < previous):
                raise ValueError("Invalid book readiness")
            segment = row["stream_epoch"]
            if segment != epoch or (previous is not None and instant - previous > BOOK_GAP_NS):
                current = []
            previous, epoch = instant, segment
            if row.get("reason") in {"before_snapshot", "duplicate"}:
                continue
            if row.get("state") != "VALID_REPLAY" or not valid_bbo(row):
                current = []
                continue
            if not current:
                current = []
                self.spans.append(current)
            current.append(row)
        self.starts = [span[0]["input_ready_ts_ns"] for span in self.spans]
        self.stamps = [[row["input_ready_ts_ns"] for row in span] for span in self.spans]

    def at(self, anchor_ns, *, require_delta=False):
        pos = bisect_right(self.starts, anchor_ns) - 1
        if pos < 0 or anchor_ns > self.stamps[pos][-1]:
            return None
        index = bisect_right(self.stamps[pos], anchor_ns) - 1
        quote = self.spans[pos][index]
        if require_delta and quote.get("kind") != "delta":
            return None
        if anchor_ns - quote["input_ready_ts_ns"] > BOOK_RECENCY_NS or not publication_fresh_at(
                quote.get("publish_ts_ns"), quote["receive_ts_ns"], anchor_ns,
                max_lag_ns=PUBLICATION_LAG_NS, clock_uncertainty_ns=CLOCK_UNCERTAINTY_NS):
            return None
        return quote
