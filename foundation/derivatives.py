"""Normalize explicitly supported public futures, option, and instrument payloads."""

from decimal import Decimal
import json
import re
from urllib.parse import parse_qs, urlsplit

import pyarrow as pa

from .alignment import BOOK_RECENCY_NS, CLOCK_UNCERTAINTY_NS, PUBLICATION_LAG_NS, publication_fresh_at
from .book import ns_timestamp
from .raw import canonical_json, digest


DECIMAL = pa.decimal128(38, 18)
COMMON = [
    ("raw_ref", pa.string()), ("connection_id", pa.string()), ("instrument_key", pa.string()),
    ("event_ts_ns", pa.int64()), ("publish_ts_ns", pa.int64()), ("receive_ts_ns", pa.int64()),
    ("available_ts_ns", pa.int64()), ("quality", pa.string()),
]
OPTION_VALUES = {
    "bid_price": "bid1Price", "ask_price": "ask1Price", "bid_size": "bid1Size", "ask_size": "ask1Size",
    "bid_iv": "bid1Iv", "ask_iv": "ask1Iv", "mark_iv": "markIv", "mark_price": "markPrice",
    "last_price": "lastPrice", "underlying_price": "underlyingPrice", "delta": "delta",
    "gamma": "gamma", "vega": "vega", "theta": "theta", "open_interest": "openInterest", "volume": "volume24h",
}
BYBIT_WS_OPTION_VALUES = {
    **OPTION_VALUES,
    "bid_price": "bidPrice", "ask_price": "askPrice", "bid_size": "bidSize", "ask_size": "askSize",
    "bid_iv": "bidIv", "ask_iv": "askIv", "mark_iv": "markPriceIv",
}
FUTURE_VALUES = {
    "mark_price": ("markPrice", "p"), "index_price": ("indexPrice", "i"), "funding_rate": ("fundingRate", "r"),
    "open_interest": ("openInterest",), "premium": ("premium",),
}
FUTURE_REST_LISTS = {
    "binance_usdm_funding", "binance_funding_info", "binance_premium_index_klines",
    "bybit_linear_oi", "bybit_linear_funding",
}
SCHEMAS = {
    "instruments": pa.schema(COMMON + [
        ("venue", pa.string()), ("market_type", pa.string()), ("symbol", pa.string()), ("base", pa.string()),
        ("quote", pa.string()), ("settle", pa.string()), ("metadata_sha256", pa.string()),
        ("quantity_unit", pa.string()), ("contract_multiplier", DECIMAL), ("tick_size", DECIMAL),
        ("lot_step", DECIMAL), ("strike", DECIMAL), ("expiry_ts_ns", pa.int64()), ("option_type", pa.string()),
        ("underlying_reference", pa.string()), ("native_status", pa.string()), ("effective_from_ns", pa.int64()),
    ]),
    "option_chain": pa.schema(COMMON + [(name, DECIMAL) for name in OPTION_VALUES] + [
        ("symbol", pa.string()), ("quote_age_ns", pa.int64()), ("reference", pa.string()),
        ("native_quote_ts_ns", pa.int64()), ("matching_engine_book_ts_ns", pa.int64()),
        ("transport_lag_ns", pa.int64()), ("observed_book_recency_ns", pa.int64()),
        ("book_raw_ref", pa.string()), ("spread", DECIMAL), ("spread_bps", DECIMAL),
        ("executable_displayed_bid_size", DECIMAL), ("executable_displayed_ask_size", DECIMAL),
        ("native_quantity_unit", pa.string()), ("greeks_model", pa.string()),
        ("strike", DECIMAL), ("expiry_ts_ns", pa.int64()), ("option_type", pa.string()),
    ]),
    "futures_state": pa.schema(COMMON + [(name, DECIMAL) for name in FUTURE_VALUES] + [
        ("symbol", pa.string()), ("open_interest_unit", pa.string()), ("funding_period_hours", pa.int32()),
        ("next_funding_ns", pa.int64()), ("channel", pa.string()),
    ]),
    "liquidations": pa.schema(COMMON + [
        ("symbol", pa.string()), ("native_side", pa.string()), ("size", DECIMAL),
        ("price", DECIMAL), ("native_quantity_unit", pa.string()), ("semantics", pa.string()),
    ]),
}


def number(value):
    if value is None or value == "":
        return None
    if type(value) not in {str, int} or not re.fullmatch(r"-?[0-9]{1,20}(?:\.[0-9]{1,18})?", str(value)):
        raise ValueError("Invalid or unsupported native decimal precision")
    return Decimal(value)


def timestamp(value):
    if value is None or value == "":
        return None
    if type(value) is str and value.isdecimal():
        value = int(value)
    return ns_timestamp(value, "ms")


def common(raw_ref, envelope, *, event=None, publish=None, quality="NORMALIZED"):
    return {
        "raw_ref": raw_ref, "connection_id": envelope["connection_id"],
        "instrument_key": envelope["instrument_key"], "receive_ts_ns": envelope["local_receive_ts_ns"],
        "available_ts_ns": None, "event_ts_ns": event, "publish_ts_ns": publish, "quality": quality,
    }


def instrument_row(item, raw_ref, envelope, *, venue, market_type):
    bybit = venue == "bybit"
    base = item.get("baseCoin" if bybit else "baseAsset")
    symbol = item.get("symbol")
    if base != "XAUT" or not isinstance(symbol, str):
        return None
    if market_type == "option":
        if not bybit:
            raise ValueError("Option metadata schema is limited to Bybit")
        match = re.fullmatch(r"XAUT-[A-Z0-9]+-([0-9]+(?:\.[0-9]+)?)-(C|P)(?:-[A-Z0-9]+)?", symbol)
        option_type = {"Call": "CALL", "Put": "PUT"}.get(item.get("optionsType"))
        if not match or option_type != {"C": "CALL", "P": "PUT"}[match[2]]:
            raise ValueError("Unrecognized native XAUT option symbol")
        strike = number(match[1])
    else:
        option_type, strike = None, None
    if bybit:
        tick = item.get("priceFilter", {}).get("tickSize")
        lot = item.get("lotSizeFilter", {}).get("qtyStep")
        expiry = timestamp(item.get("deliveryTime"))
    else:
        filters = {value.get("filterType"): value for value in item.get("filters", [])}
        tick = filters.get("PRICE_FILTER", {}).get("tickSize")
        lot = filters.get("LOT_SIZE", {}).get("stepSize")
        expiry = timestamp(item.get("deliveryDate"))
    if market_type in {"spot", "perpetual"}:
        expiry = None
    version = digest(canonical_json(item))
    normalized = common(raw_ref, envelope, quality="METADATA_UNIT_UNKNOWN")
    return {
        **normalized, "instrument_key": f"{venue}:{market_type}:{symbol}:{version}",
        "venue": venue, "market_type": market_type, "symbol": symbol, "base": base,
        "quote": item.get("quoteCoin" if bybit else "quoteAsset"),
        "settle": item.get("settleCoin" if bybit else "marginAsset"),
        "metadata_sha256": version, "quantity_unit": None, "contract_multiplier": None,
        "tick_size": number(tick), "lot_step": number(lot), "expiry_ts_ns": expiry,
        "strike": strike, "option_type": option_type, "underlying_reference": None,
        "native_status": item.get("status"), "effective_from_ns": None,
    }


def quote_quality(fields, age_ns, max_age_ns):
    prices = (fields["bid_price"], fields["ask_price"])
    if all(value is None for value in prices):
        return "MISSING_QUOTE"
    if prices == (Decimal(0), Decimal(0)):
        return "EMPTY_QUOTE"
    if any(value is not None and value < 0 for value in prices):
        return "INVALID_QUOTE"
    if not all(prices):
        return "ONE_SIDED_QUOTE"
    if prices[0] >= prices[1]:
        return "CROSSED_QUOTE"
    if age_ns is None:
        return "QUOTE_AGE_UNKNOWN"
    if age_ns < 0:
        return "CLOCK_SKEW"
    if age_ns > max_age_ns:
        return "STALE_QUOTE"
    return "VALID_QUOTE"


def quote_observations(values, *, native_quote, published, received):
    bid, ask = values["bid_price"], values["ask_price"]
    bid_size, ask_size = values["bid_size"], values["ask_size"]
    two_sided = bid is not None and ask is not None and 0 < bid < ask
    spread = ask - bid if two_sided else None
    spread_bps = (spread * 20_000 / (bid + ask)).quantize(Decimal("0.000000000001")) if two_sided else None
    return {
        "native_quote_ts_ns": native_quote,
        "quote_age_ns": received - native_quote if native_quote is not None else None,
        "transport_lag_ns": received - published if published is not None else None,
        "matching_engine_book_ts_ns": None, "observed_book_recency_ns": None, "book_raw_ref": None,
        "spread": spread, "spread_bps": spread_bps,
        "executable_displayed_bid_size": bid_size if two_sided and bid_size and bid_size > 0 else None,
        "executable_displayed_ask_size": ask_size if two_sided and ask_size and ask_size > 0 else None,
    }


def match_observed_option_book(quote, book, *, max_recency_ns):
    """Attach independent book evidence without replacing any ticker clocks."""
    ready = book["input_ready_ts_ns"]
    received = quote["receive_ts_ns"]
    if (max_recency_ns <= 0 or quote["instrument_key"] != book["instrument_key"]
            or not 0 <= received - ready <= max_recency_ns
            or (quote["bid_price"], quote["ask_price"], quote["bid_size"], quote["ask_size"])
            != (book["best_bid"], book["best_ask"], book["bid_size"], book["ask_size"])
            or quote["executable_displayed_bid_size"] is None or quote["executable_displayed_ask_size"] is None):
        return quote
    return {**quote, "matching_engine_book_ts_ns": book["event_ts_ns"],
            "observed_book_recency_ns": received - ready, "book_raw_ref": book["raw_ref"]}


def align_observed_option_book(quote, book):
    """Attach same-session book context without imputing quote age."""
    received = quote["receive_ts_ns"]
    if not publication_fresh_at(quote["publish_ts_ns"], received, received, max_lag_ns=PUBLICATION_LAG_NS,
                                clock_uncertainty_ns=CLOCK_UNCERTAINTY_NS):
        return quote
    observed = book.at(received)
    return match_observed_option_book(quote, observed, max_recency_ns=BOOK_RECENCY_NS) if observed else quote


def rest_future_observations(envelope, message, symbol):
    source = envelope["source_id"]
    if source in {"binance_usdm_funding", "binance_funding_info"} and isinstance(message, list):
        for item in message:
            if item.get("symbol") == symbol:
                yield {**item, "time": item.get("fundingTime")}, source
    elif source == "binance_premium_index_klines" and isinstance(message, list):
        endpoint = envelope["provenance"].get("endpoint", "")
        if parse_qs(urlsplit(endpoint).query).get("symbol") != [symbol]:
            return
        for item in message:
            if len(item) != 12:
                raise ValueError("Unexpected Binance premium index bar schema")
            if timestamp(item[6]) < envelope["local_receive_ts_ns"]:
                yield {"symbol": symbol, "time": item[6], "premium": item[4]}, source
    elif source in {"bybit_linear_oi", "bybit_linear_funding"} and isinstance(message, dict) and message.get("retCode") == 0:
        result = message.get("result", {})
        if result.get("symbol") != symbol and source == "bybit_linear_oi":
            return
        for item in result.get("list", []):
            if item.get("symbol", symbol) != symbol:
                continue
            yield {**item, "symbol": symbol, "time": item.get("timestamp", item.get("fundingRateTimestamp"))}, source
    elif isinstance(message, dict) and message.get("symbol") == symbol:
        yield message, source


def future_row(native, sensor, published, raw_ref, envelope, symbol, quantity_unit):
    values = {}
    for key, names in FUTURE_VALUES.items():
        values[key] = number(next((native[name] for name in names if name in native), None))
    if sensor != "markPriceUpdate" and "lastFundingRate" in native:
        values["funding_rate"] = number(native["lastFundingRate"])
    period = native.get("fundingIntervalHour", native.get("fundingIntervalHours"))
    if period is not None and (not str(period).isdecimal() or int(period) <= 0):
        raise ValueError("Invalid native funding interval")
    if period is None and not any(value is not None for value in values.values()):
        return None
    return {
        **common(raw_ref, envelope, event=timestamp(native.get("time")), publish=published,
                 quality="PARTIAL_OBSERVATION" if any(value is None for value in values.values()) else "NORMALIZED"),
        **values, "symbol": symbol, "channel": sensor or "rest",
        "open_interest_unit": quantity_unit, "funding_period_hours": None if period is None else int(period),
        "next_funding_ns": timestamp(native.get("nextFundingTime", native.get("T") if sensor == "markPriceUpdate" else None)),
    }


def rows(stream, *, table, protocol, symbol, instrument_key, quantity_unit=None, max_age_ns=5_000_000_000, metadata=None):
    if symbol != "XAUTUSDT" and not (protocol == "bybit" and symbol.startswith("XAUT-")):
        raise ValueError("Unexpected XAUT instrument identity")
    if table == "option_chain" and (protocol != "bybit" or not symbol.startswith("XAUT-")):
        raise ValueError("Option chain requires a discovered Bybit XAUT contract")
    if metadata is not None and (metadata["instrument_key"] != instrument_key or metadata["symbol"] != symbol):
        raise ValueError("Metadata key or symbol mismatch")
    for raw_ref, envelope, payload in stream:
        if envelope["channel"] not in {"ws_raw", "rest_json"}:
            continue
        if envelope["instrument_key"] != instrument_key:
            raise ValueError("Normalization cannot mix metadata versions")
        message = json.loads(payload)
        rest_state = envelope["channel"] == "rest_json" and table == "futures_state"
        if rest_state and envelope["source_id"] in FUTURE_REST_LISTS:
            for observation, sensor in rest_future_observations(envelope, message, symbol):
                row = future_row(observation, sensor, None, raw_ref, envelope, symbol, quantity_unit)
                if row is not None:
                    yield row
            continue
        if not isinstance(message, dict):
            raise ValueError("Unexpected derivatives message")
        if table == "liquidations":
            yield from liquidation_rows(message, raw_ref, envelope, protocol, symbol, quantity_unit)
            continue
        channel = message.get("topic", message.get("e"))
        if protocol == "bybit":
            if channel == f"tickers.{symbol}":
                native = message["data"]
                published = timestamp(message.get("ts"))
            elif envelope["channel"] == "rest_json" and message.get("retCode") == 0:
                published = None
                native = next((item for item in message["result"]["list"] if item.get("symbol") == symbol), {})
            else:
                continue
        elif channel == "markPriceUpdate" or envelope["channel"] == "rest_json":
            published = timestamp(message.get("E"))
            native = message
        else:
            continue
        if native.get("symbol", native.get("s")) != symbol:
            continue
        if table == "option_chain":
            # Bybit WS snapshots use different field names from the REST chain.
            native_fields = BYBIT_WS_OPTION_VALUES if channel == f"tickers.{symbol}" else OPTION_VALUES
            values = {key: number(native.get(source, native.get(OPTION_VALUES[key]))) for key, source in native_fields.items()}
            quote_ns = timestamp(native.get("timestamp"))
            received = envelope["local_receive_ts_ns"]
            age = received - quote_ns if quote_ns is not None else None
            sizes = (values["bid_size"], values["ask_size"])
            quality = quote_quality(values, age, max_age_ns)
            if quality == "VALID_QUOTE" and not all(size is not None and size > 0 for size in sizes):
                quality = "QUOTE_SIZE_UNKNOWN_OR_EMPTY"
            yield {
                **common(raw_ref, envelope, event=quote_ns, publish=published, quality=quality),
                **values, "symbol": symbol, "reference": None,
                **quote_observations(values, native_quote=quote_ns, published=published, received=received),
                "native_quantity_unit": quantity_unit, "greeks_model": None,
                **{key: (metadata or {}).get(key) for key in ("strike", "expiry_ts_ns", "option_type")},
            }
        else:
            normalized = future_row(native, channel or envelope["source_id"], published,
                                    raw_ref, envelope, symbol, quantity_unit)
            if normalized is not None:
                yield normalized


def liquidation_rows(message, raw_ref, envelope, protocol, symbol, quantity_unit):
    if protocol == "binance_usdm" and message.get("e") == "forceOrder":
        order = message["o"]
        if order.get("s") == symbol:
            yield {
                **common(raw_ref, envelope, event=timestamp(order.get("T")), publish=timestamp(message.get("E"))),
                "symbol": symbol, "native_side": order.get("S"), "size": number(order.get("q")),
                "price": number(order.get("p")), "native_quantity_unit": quantity_unit,
                "semantics": "binance_force_order_order_side_last_snapshot_per_window",
            }
    elif protocol == "bybit" and message.get("topic") == f"allLiquidation.{symbol}":
        for trade in message["data"]:
            if trade.get("s") == symbol:
                yield {
                    **common(raw_ref, envelope, event=timestamp(trade.get("T")), publish=timestamp(message.get("ts"))),
                    "symbol": symbol, "native_side": trade.get("S"), "size": number(trade.get("v")),
                    "price": number(trade.get("p")), "native_quantity_unit": quantity_unit,
                    "semantics": "bybit_all_liquidation_position_side_bankruptcy_price",
                }
