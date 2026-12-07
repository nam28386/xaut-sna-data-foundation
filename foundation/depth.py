"""Persist source deltas, full-depth checkpoints, BBO and quality intervals."""

from collections import defaultdict
from decimal import Decimal

import pyarrow as pa

from .replay import CHECKPOINT_SCHEMA, replay_books, write_partitions


KEYS = [
    ("raw_ref", pa.string()), ("connection_id", pa.string()), ("instrument_key", pa.string()),
    ("receive_ts_ns", pa.int64()), ("available_ts_ns", pa.int64()),
    ("input_ready_ts_ns", pa.int64()),
]
DECIMAL = pa.decimal128(38, 18)
SCHEMAS = {
    "book_checkpoints": CHECKPOINT_SCHEMA,
    "book_updates": pa.schema(KEYS + [
        ("event_ts_ns", pa.int64()), ("publish_ts_ns", pa.int64()), ("ingest_seq", pa.int64()),
        ("kind", pa.string()), ("state", pa.string()), ("sequence", pa.int64()),
        ("sequence_first", pa.int64()), ("sequence_previous", pa.int64()), ("cross_sequence", pa.int64()),
        ("side", pa.string()), ("price", DECIMAL), ("absolute_size", DECIMAL),
    ]),
    "book_levels": pa.schema(KEYS + [
        ("state_sha256", pa.string()), ("side", pa.string()), ("level", pa.int32()),
        ("price", DECIMAL), ("quantity", DECIMAL),
    ]),
    "bbo": pa.schema(KEYS + [
        ("event_ts_ns", pa.int64()), ("publish_ts_ns", pa.int64()),
        ("best_bid", DECIMAL), ("best_ask", DECIMAL), ("bid_size", DECIMAL), ("ask_size", DECIMAL),
    ]),
    "quality_intervals": pa.schema(KEYS + [
        ("end_receive_ts_ns", pa.int64()), ("state", pa.string()), ("reason", pa.string()),
        ("end_raw_ref", pa.string()), ("end_input_ready_ts_ns", pa.int64()),
    ]),
}
SCHEMAS["option_book_updates"] = SCHEMAS["book_updates"]


def keys(row):
    return {name: row[name] for name, _ in KEYS}


def levels(mapping, reverse):
    return sorted(mapping.items(), reverse=reverse)


def native_fields(message, protocol, kind):
    if protocol == "bybit":
        data = message["data"]
        return (data["b"], data["a"]), (None, None, data.get("seq"))
    if kind == "snapshot":
        return (message["bids"], message["asks"]), (None, None, None)
    return (message["b"], message["a"]), (message["U"], message.get("pu"), None)


def derived_rows(events, *, market_type, stride):
    if stride < 1:
        raise ValueError("Checkpoint interval must be positive")
    previous = {}
    seen_valid = 0
    output_table = "option_book_updates" if market_type == "option" else "book_updates"
    for row, book, message in events:
        base = keys(row)
        emitted = []
        connection = row["connection_id"]
        open_interval = previous.get(connection)
        if open_interval is None or (open_interval["state"], open_interval["reason"]) != (row["state"], row["reason"]):
            if open_interval is not None:
                emitted.append(("quality_intervals", {
                    **open_interval, "end_receive_ts_ns": row["receive_ts_ns"], "end_raw_ref": row["raw_ref"],
                    "end_input_ready_ts_ns": row["input_ready_ts_ns"],
                }))
            previous[connection] = {**base, "state": row["state"], "reason": row["reason"]}
        if row["state"] == "VALID_REPLAY":
            checkpoint = seen_valid % stride == 0 or row["kind"] == "snapshot"
            seen_valid += 1
            for side, summary in (("bid", row["best_bid"]), ("ask", row["best_ask"])):
                mapping = book.level_bid if side == "bid" else book.level_ask
                value = Decimal(summary) if summary is not None else None
                base[f"best_{side}"] = value
                base[f"{side}_size"] = mapping.get(value)
                if checkpoint:
                    for rank, (price, quantity) in enumerate(levels(mapping, side == "bid"), 1):
                        emitted.append(("book_levels", {
                            **keys(row), "state_sha256": row["state_sha256"], "side": side, "level": rank,
                            "price": price, "quantity": quantity,
                        }))
            emitted.append(("bbo", {
                **base, "event_ts_ns": row["event_ts_ns"], "publish_ts_ns": row["publish_ts_ns"],
            }))
            if checkpoint:
                emitted.append(("book_checkpoints", row))
        elif row["state"] in {"INVALID", "RECOVERING"}:
            emitted.append(("book_checkpoints", row))
        if isinstance(message, dict) and (
            row["state"] == "VALID_REPLAY" or row["reason"] == "awaiting_delta_bridge"
        ):
            pairs, (first, prev, cross) = native_fields(message, book.protocol, row["kind"])
            for side, entries in zip(("bid", "ask"), pairs, strict=True):
                for price, size in entries:
                    emitted.append((output_table, {
                        **keys(row), "event_ts_ns": row["event_ts_ns"], "publish_ts_ns": row["publish_ts_ns"],
                        "ingest_seq": row["ingest_seq"], "kind": row["kind"], "state": row["state"],
                        "sequence": row["sequence"], "sequence_first": first, "sequence_previous": prev,
                        "cross_sequence": cross, "side": side, "price": Decimal(price), "absolute_size": Decimal(size),
                    }))
        yield from emitted
    for entry in previous.values():
        yield "quality_intervals", {**entry, "end_receive_ts_ns": None, "end_raw_ref": None,
                                    "end_input_ready_ts_ns": None}


def write_depth(raw, snapshots, store, *, protocol, symbol, instrument_key, market_type, stride, max_rows):
    events = replay_books(raw, protocol=protocol, symbol=symbol, instrument_key=instrument_key,
                          initial_snapshots=snapshots)
    buckets = defaultdict(list)
    for index, (table, row) in enumerate(derived_rows(events, market_type=market_type, stride=stride)):
        if index == max_rows:
            raise ValueError("Full-depth replay row limit exceeded")
        buckets[table].append(row)
    venue = "bybit" if protocol == "bybit" else "binance"
    return {
        table: write_partitions(
            rows, SCHEMAS[table], store.root.parent / "normalized" / table,
            venue=venue, market_type=market_type, max_rows=max_rows, max_bytes=store.quota_bytes, store=store,
        ) for table, rows in buckets.items()
    }
