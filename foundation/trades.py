"""Normalize native trade messages while preserving IDs, units and clocks."""

from dataclasses import dataclass
from decimal import Decimal
import json

import pyarrow as pa

from .archive import checked_decimals
from .book import ns_timestamp


TRADE_SCHEMA = pa.schema([
    ("raw_ref", pa.string()), ("connection_id", pa.string()), ("instrument_key", pa.string()),
    ("event_ts_ns", pa.int64()), ("exchange_publish_ts_ns", pa.int64()),
    ("receive_ts_ns", pa.int64()), ("available_ts_ns", pa.int64()),
    ("native_trade_id", pa.string()), ("native_id_scope", pa.string()),
    ("price", pa.decimal128(38, 18)), ("quantity", pa.decimal128(38, 18)),
    ("native_quantity_unit", pa.string()), ("taker_side", pa.string()),
    ("aggregation", pa.string()), ("quality", pa.string()),
])


@dataclass(frozen=True)
class NativeTrade:
    native_id: str
    scope: str
    event_time: int
    publish_time: int | None
    price: Decimal
    quantity: Decimal
    side: str
    aggregation: str


def public_trade(payload, *, protocol, symbol):
    if protocol == "bybit":
        topic = payload.get("topic")
        if not isinstance(topic, str) or not topic.startswith("publicTrade."):
            return
        for item in payload["data"]:
            if item["s"] != symbol:
                continue
            yield make_trade(item["i"], "bybit_public_trade", item["T"], payload.get("ts"),
                             item["p"], item["v"], {"Buy": "BUY", "Sell": "SELL"}.get(item.get("S"), "UNKNOWN"),
                             "as_reported")
        return
    event = payload.get("e")
    if event not in {"trade", "aggTrade"}:
        return
    if payload["s"] != symbol:
        raise ValueError("Binance trade instrument mismatch")
    maker = payload.get("m")
    side = "SELL" if maker is True else "BUY" if maker is False else "UNKNOWN"
    yield make_trade(
        payload["a" if event == "aggTrade" else "t"], f"{protocol}_{event}", payload["T"], payload.get("E"),
        payload["p"], payload["q"], side, "aggregate" if event == "aggTrade" else "individual",
    )


def make_trade(native_id, scope, event_time, publish_time, price, quantity, side, aggregation):
    if type(native_id) not in {int, str} or not str(native_id) or type(event_time) is not int:
        raise ValueError("Missing native trade identity or timestamp")
    price_value, quantity_value = checked_decimals((price, quantity))
    if min(price_value, quantity_value) <= 0:
        raise ValueError("Trade price and quantity must be positive")
    if any(value.adjusted() >= 20 or value.as_tuple().exponent < -18 for value in (price_value, quantity_value)):
        raise ValueError("Trade precision exceeds supported Parquet schema")
    return NativeTrade(
        str(native_id), scope, ns_timestamp(event_time, "ms"), ns_timestamp(publish_time, "ms"),
        price_value, quantity_value, side, aggregation,
    )


def trade_rows(stream, *, protocol, symbol, instrument_key, quantity_unit, max_trades):
    if protocol not in {"binance_spot", "binance_usdm", "bybit"}:
        raise ValueError("Unknown trade protocol")
    if symbol != "XAUTUSDT" and not (protocol == "bybit" and symbol.startswith("XAUT-")):
        raise ValueError("Trades must resolve to XAUT")
    seen = {}
    for raw_ref, envelope, bytes_ in stream:
        if envelope["channel"] != "ws_raw":
            continue
        option_base_stream = (protocol == "bybit" and symbol.startswith("XAUT-") and
                              envelope["instrument_key"] is None and
                              envelope["provenance"].get("subscription") == ["publicTrade.XAUT"])
        if envelope["instrument_key"] != instrument_key and not option_base_stream:
            raise ValueError("Trade stream crosses instrument identity versions")
        payload = json.loads(bytes_)
        if not isinstance(payload, dict):
            raise ValueError("Invalid trade payload type")
        if protocol.startswith("binance"):
            payload = payload.get("data", payload)
            if not isinstance(payload, dict):
                raise ValueError("Invalid Binance trade wrapper")
        for trade in public_trade(payload, protocol=protocol, symbol=symbol):
            identity = (trade.scope, trade.native_id)
            if identity in seen:
                if seen[identity] != trade:
                    raise ValueError("Conflicting native trade identity")
                continue
            if len(seen) == max_trades:
                raise ValueError("Trade normalization row limit exceeded")
            seen[identity] = trade
            yield {
                "raw_ref": raw_ref, "connection_id": envelope["connection_id"],
                "instrument_key": instrument_key, "event_ts_ns": trade.event_time,
                "exchange_publish_ts_ns": trade.publish_time, "receive_ts_ns": envelope["local_receive_ts_ns"],
                "available_ts_ns": None, "native_trade_id": trade.native_id, "native_id_scope": trade.scope,
                "price": trade.price, "quantity": trade.quantity, "native_quantity_unit": quantity_unit,
                "taker_side": trade.side, "aggregation": trade.aggregation,
                "quality": "NORMALIZED" if quantity_unit is not None else "UNKNOWN_QUANTITY_UNIT",
            }


def unique_trade_rows(rows, *, max_trades):
    """Merge compatible partitions without collapsing aggregates into executions."""
    seen = {}
    for row in rows:
        identity = tuple(row[name] for name in (
            "instrument_key", "native_id_scope", "native_trade_id", "aggregation",
        ))
        economics = tuple(row[name] for name in (
            "event_ts_ns", "price", "quantity", "native_quantity_unit", "taker_side",
        ))
        if identity in seen:
            if seen[identity] != economics:
                raise ValueError("Conflicting native trade identity across partitions")
            continue
        if len(seen) >= max_trades:
            raise ValueError("Merged trade row limit exceeded")
        seen[identity] = economics
        yield row
