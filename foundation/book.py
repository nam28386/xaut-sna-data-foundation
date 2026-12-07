"""Venue-specific reconstruction of public, aggregated XAUT order books."""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import re

from .raw import canonical_json, digest


def ns_timestamp(value, unit):
    if value is None:
        return None
    if type(value) is not int or value < 0:
        raise ValueError("Timestamp must be a nonnegative integer")
    return value * {"ms": 1_000_000, "us": 1_000, "ns": 1}[unit]


def decimal_text(value):
    text = format(value, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def identifier(value):
    if type(value) is not int or value < 0:
        raise ValueError("Expected nonnegative native sequence")
    return value


def levels(target, incoming):
    if not isinstance(incoming, list):
        raise ValueError("Expected a list of book levels")
    for level in incoming:
        if not isinstance(level, list) or len(level) != 2 or any(type(x) is not str for x in level):
            raise ValueError("Expected native string price and size")
        if any(not re.fullmatch(r"-?[0-9]{1,32}(?:\.[0-9]{1,32})?", item) for item in level):
            raise ValueError("Invalid native decimal representation")
        price, size = map(Decimal, level)
        if not price.is_finite() or not size.is_finite() or price <= 0 or size < 0:
            raise ValueError("Invalid price or quantity")
        if size == 0:
            target.pop(price, None)
        else:
            target[price] = size


@dataclass(frozen=True)
class BookEvent:
    kind: str
    sequence: int | None
    event_ts_ns: int | None
    publish_ts_ns: int | None
    state: str
    reason: str
    state_sha256: str | None
    best_bid: str | None
    best_ask: str | None


class OrderBook:
    def __init__(self, protocol, symbol):
        if protocol not in {"binance_spot", "binance_usdm", "bybit"}:
            raise ValueError("Unknown order book protocol")
        if symbol != "XAUTUSDT" and not (protocol == "bybit" and symbol.startswith("XAUT-")):
            raise ValueError("Order book is limited to discovered XAUT instruments")
        self.protocol = protocol
        self.symbol = symbol
        self.last = None
        self.level_bid = {}
        self.level_ask = {}
        self.synced = False
        self.native_fingerprint = None

    def reset(self, reason):
        self.last = None
        self.level_bid = {}
        self.level_ask = {}
        self.synced = False
        self.native_fingerprint = None
        return BookEvent("boundary", None, None, None, "RECOVERING", reason, None, None, None)

    def unavailable(self, kind, sequence, event, publish, state, reason):
        return BookEvent(kind, sequence, event, publish, state, reason, None, None, None)

    def invalid(self, kind, sequence, event, publish, reason):
        self.reset(reason)
        return self.unavailable(kind, sequence, event, publish, "INVALID", reason)

    def apply(self, message, *, kind):
        sequence = event = publish = None
        try:
            if kind not in {"snapshot", "delta"}:
                raise ValueError("Unknown snapshot/delta flag")
            if self.protocol == "bybit":
                data = message["data"]
                if data["s"] != self.symbol or message["type"] != kind:
                    raise ValueError("Wrong instrument or message type")
                sequence = identifier(data["u"])
                if "seq" in data:
                    identifier(data["seq"])
                event = ns_timestamp(message.get("cts"), "ms")
                publish = ns_timestamp(message.get("ts"), "ms")
                bids, asks = data["b"], data["a"]
            elif kind == "snapshot":
                sequence = identifier(message["lastUpdateId"])
                # The caller must bind the REST snapshot to the requested instrument.
                if message.get("symbol", self.symbol) != self.symbol:
                    raise ValueError("Wrong snapshot instrument")
                event = ns_timestamp(message.get("T"), "ms")
                publish = ns_timestamp(message.get("E"), "ms")
                bids, asks = message["bids"], message["asks"]
            else:
                if message["s"] != self.symbol or message["e"] != "depthUpdate":
                    raise ValueError("Wrong instrument or message type")
                sequence = identifier(message["u"])
                event = ns_timestamp(message.get("T"), "ms")
                publish = ns_timestamp(message.get("E"), "ms")
                bids, asks = message["b"], message["a"]
            fingerprint_data = {"sequence": sequence, "b": bids, "a": asks}
            if kind == "delta" and self.protocol != "bybit":
                fingerprint_data["first"] = message["U"]
                fingerprint_data["previous"] = message.get("pu")
            fingerprint = digest(canonical_json(fingerprint_data))

            if kind == "delta":
                if self.last is None:
                    return self.unavailable(kind, sequence, event, publish, "RECOVERING", "snapshot_required")
                reason = self.check_delta(message, sequence, fingerprint)
                if reason in {"duplicate", "before_snapshot"}:
                    return self.unavailable(kind, sequence, event, publish, "PARTIAL", reason)
                if reason:
                    return self.invalid(kind, sequence, event, publish, reason)

            new_bids = {} if kind == "snapshot" else self.level_bid.copy()
            new_asks = {} if kind == "snapshot" else self.level_ask.copy()
            levels(new_bids, bids)
            levels(new_asks, asks)
            bid = max(new_bids, default=None)
            ask = min(new_asks, default=None)
            if bid is not None and ask is not None and bid >= ask:
                return self.invalid(kind, sequence, event, publish, "crossed_or_locked_book")
        except (KeyError, InvalidOperation, ValueError, TypeError):
            return self.invalid(kind, sequence, event, publish, "invalid_native_message")

        self.level_bid, self.level_ask = new_bids, new_asks
        self.last = sequence
        self.native_fingerprint = fingerprint
        self.synced = self.protocol == "bybit" or kind == "delta"
        if not self.synced:
            return self.unavailable(kind, sequence, event, publish, "RECOVERING", "awaiting_delta_bridge")
        state = {
            "protocol": self.protocol,
            "symbol": self.symbol,
            "sequence": sequence,
            "bids": [[decimal_text(price), decimal_text(new_bids[price])] for price in sorted(new_bids, reverse=True)],
            "asks": [[decimal_text(price), decimal_text(new_asks[price])] for price in sorted(new_asks)],
        }
        return BookEvent(
            kind, sequence, event, publish, "VALID_REPLAY", "applied", digest(canonical_json(state)),
            decimal_text(bid) if bid is not None else None, decimal_text(ask) if ask is not None else None,
        )

    def check_delta(self, message, sequence, fingerprint):
        if self.protocol == "bybit":
            if sequence == 1:
                return "restart_requires_snapshot"
            if sequence == self.last:
                return "duplicate" if fingerprint == self.native_fingerprint else "conflicting_duplicate"
            # Bybit IDs may skip. A transport break must be represented separately.
            return "out_of_order" if sequence < self.last else None
        first = identifier(message["U"])
        if first > sequence:
            return "invalid_update_range"
        if self.protocol == "binance_spot":
            if sequence <= self.last:
                return "duplicate" if self.synced else "before_snapshot"
            return "update_gap" if first > self.last + 1 else None

        previous = identifier(message["pu"])
        if not self.synced:
            if sequence < self.last:
                return "before_snapshot"
            return None if first <= self.last <= sequence else "snapshot_bridge_gap"
        if sequence <= self.last:
            return "duplicate" if sequence < self.last or fingerprint == self.native_fingerprint else "conflicting_duplicate"
        return "previous_update_gap" if previous != self.last else None
