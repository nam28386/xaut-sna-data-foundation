"""Capture public Bybit instrument pages before resolving XAUT identities."""

import json
from time import sleep, time_ns
from urllib.parse import urlencode
from uuid import uuid4

from .archive import SourceError, get_public
from .derivatives import instrument_row
from .raw import Record
from .replay import write_partitions
from .derivatives import SCHEMAS


SOURCE = "bybit_instruments"
CONNECTION = "https_pagination"
BASE = "https://api.bybit.com/v5/market/instruments-info"


def discover(client, store, *, category, code_revision, max_pages=5):
    if category not in {"spot", "linear", "inverse", "option"} or not 1 <= max_pages <= 5:
        raise ValueError("Invalid Bybit discovery scope")
    run_id = uuid4().hex
    refs = []
    cursor = ""
    seen = set()
    complete = False
    for index in range(max_pages):
        query = {"category": category}
        if category == "spot":
            query["symbol"] = "XAUTUSDT"
        else:
            query.update(baseCoin="XAUT", limit=100)
            if cursor:
                query["cursor"] = cursor
        if index:
            sleep(1)
        body = get_public(client, BASE + "?" + urlencode(query), min(8_000_000, store.chunk_bytes // 2))
        # Keep opaque cursor and payload outside logs and Git.
        record = Record(
            run_id, SOURCE, CONNECTION, "instrument_page", None, index, time_ns(), body, {},
            {"endpoint": BASE, "category": category, "page": index + 1},
        )
        refs.append(store.append([record], code_revision=code_revision))
        payload = json.loads(body)
        if not isinstance(payload, dict) or payload.get("retCode") != 0:
            raise SourceError("PAYLOAD_INVALID")
        result = payload.get("result")
        if not isinstance(result, dict) or result.get("category") != category or not isinstance(result.get("list"), list):
            raise SourceError("PAYLOAD_INVALID")
        cursor = result.get("nextPageCursor") or ""
        if not cursor:
            complete = True
            break
        if not isinstance(cursor, str) or cursor in seen or len(cursor) > 1024:
            raise SourceError("INVALID_CURSOR")
        seen.add(cursor)
    entries = instrument_rows(store, run_id)
    partitions = {
        product: write_partitions(
            (item for item in entries if item["market_type"] == product), SCHEMAS["instruments"],
            store.root.parent / "normalized" / "instruments", venue="bybit", market_type=product,
            max_rows=500, max_bytes=store.quota_bytes, store=store,
        )
        for product in sorted({item["market_type"] for item in entries})
    }
    return {"run_id": run_id, "pages": refs, "complete": complete, "instruments": entries, "partitions": partitions}


def instrument_rows(store, run_id):
    rows = {}
    for reference, envelope, body in store.iter_stream(run_id, SOURCE, CONNECTION):
        category = envelope["provenance"]["category"]
        message = json.loads(body)
        if not isinstance(message, dict) or message.get("retCode") != 0:
            raise SourceError("PAYLOAD_INVALID")
        for item in message["result"]["list"]:
            if not isinstance(item, dict):
                raise SourceError("PAYLOAD_INVALID")
            if category in {"linear", "inverse"}:
                native_kind = item.get("contractType", "")
                if native_kind.endswith("Perpetual"):
                    market = "perpetual"
                elif native_kind.endswith("Futures"):
                    market = "dated_future"
                else:
                    continue
            else:
                market = category
            row = instrument_row(item, reference, envelope, venue="bybit", market_type=market)
            if row is not None and row["instrument_key"] not in rows:
                rows[row["instrument_key"]] = row
    return list(rows.values())


def option_topics(store, run_id, instrument_key, *, now_ns=None):
    current = time_ns() if now_ns is None else now_ns
    entry = next((item for item in instrument_rows(store, run_id) if item["instrument_key"] == instrument_key), None)
    if entry is None or entry["market_type"] != "option" or entry["native_status"] != "Trading":
        raise ValueError("An observed active Bybit option is required")
    if not entry["expiry_ts_ns"] or entry["expiry_ts_ns"] <= current:
        raise ValueError("Discovered option expiry is missing or passed")
    age = current - entry["receive_ts_ns"]
    if not 0 <= age <= 900_000_000_000:
        raise ValueError("Repeat metadata discovery before subscribing")
    symbol = entry["symbol"]
    return [f"tickers.{symbol}", f"orderbook.25.{symbol}", "publicTrade.XAUT"]


def discover_binance(client, store, *, market, code_revision):
    scopes = {
        "spot": "https://data-api.binance.vision/api/v3/exchangeInfo?symbol=XAUTUSDT",
        "perpetual": "https://fapi.binance.com/fapi/v1/exchangeInfo",
    }
    url = scopes[market]
    run_id = uuid4().hex
    content = get_public(client, url, min(8_000_000, store.chunk_bytes // 2))
    received = time_ns()
    record = Record(run_id, "binance_instruments", "https_metadata", "instrument_page", None, 0, received,
                    content, {}, {"endpoint": url, "market": market})
    checksum = store.append([record], code_revision=code_revision)
    payload = json.loads(content)
    symbols = payload.get("symbols") if isinstance(payload, dict) else None
    if not isinstance(symbols, list):
        raise SourceError("PAYLOAD_INVALID")
    entries = []
    for native in symbols:
        if not isinstance(native, dict):
            raise SourceError("PAYLOAD_INVALID")
        if native.get("baseAsset") != "XAUT" or (market == "spot" and native.get("symbol") != "XAUTUSDT"):
            continue
        product = market
        if market == "perpetual" and native.get("contractType") != "PERPETUAL":
            # Delivery date and explicitly identified native product are required.
            if native.get("contractType") not in {
                "CURRENT_QUARTER", "NEXT_QUARTER", "CURRENT_MONTH", "NEXT_MONTH",
            } or not native.get("deliveryDate"):
                continue
            product = "dated_future"
        row = instrument_row(native, checksum + ":0", record.as_envelope(), venue="binance", market_type=product)
        if row is not None:
            entries.append(row)
    partitions = {
        product: write_partitions(
            (item for item in entries if item["market_type"] == product), SCHEMAS["instruments"],
            store.root.parent / "normalized" / "instruments", venue="binance", market_type=product,
            max_rows=500, max_bytes=store.quota_bytes, store=store,
        ) for product in sorted({item["market_type"] for item in entries})
    }
    return {"run_id": run_id, "pages": [checksum], "complete": True, "instruments": entries, "partitions": partitions}
