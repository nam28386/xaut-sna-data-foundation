"""Persist source deltas, full-depth checkpoints, BBO and quality intervals."""

from collections import defaultdict
from decimal import Decimal

import pyarrow as pa

from .alignment import BOOK_GAP_NS, valid_bbo
from .replay import CHECKPOINT_SCHEMA, replay_books, write_partitions


KEYS = [
    ("raw_ref", pa.string()), ("connection_id", pa.string()), ("instrument_key", pa.string()),
    ("receive_ts_ns", pa.int64()), ("available_ts_ns", pa.int64()),
    ("input_ready_ts_ns", pa.int64()),
    ("stream_epoch", pa.string()), ("input_role", pa.string()),
]
DECIMAL = pa.decimal128(38, 18)
SCHEMAS = {
    "book_checkpoints": CHECKPOINT_SCHEMA.append(pa.field("stream_epoch", pa.string()))
    .append(pa.field("input_role", pa.string())).append(pa.field("bbo_eligible", pa.bool_())),
    "book_updates": pa.schema(KEYS + [
        ("event_ts_ns", pa.int64()), ("publish_ts_ns", pa.int64()), ("ingest_seq", pa.int64()),
        ("kind", pa.string()), ("state", pa.string()), ("sequence", pa.int64()),
        ("sequence_first", pa.int64()), ("sequence_previous", pa.int64()), ("cross_sequence", pa.int64()),
        ("side", pa.string()), ("price", DECIMAL), ("absolute_size", DECIMAL),
        ("bbo_eligible", pa.bool_()), ("ofi_eligible", pa.bool_()),
    ]),
    "book_levels": pa.schema(KEYS + [
        ("state_sha256", pa.string()), ("side", pa.string()), ("level", pa.int32()),
        ("price", DECIMAL), ("quantity", DECIMAL),
        ("level_observed_ready_ts_ns", pa.int64()), ("level_observed_raw_ref", pa.string()),
    ]),
    "bbo": pa.schema(KEYS + [
        ("event_ts_ns", pa.int64()), ("publish_ts_ns", pa.int64()),
        ("best_bid", DECIMAL), ("best_ask", DECIMAL), ("bid_size", DECIMAL), ("ask_size", DECIMAL),
        ("kind", pa.string()),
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
    previous = None
    eligibility = None
    seen_valid = 0
    level_origin = {}
    prior_quote = None
    output_table = "option_book_updates" if market_type == "option" else "book_updates"
    for row, book, message in events:
        base = keys(row)
        quote = {}
        if row["state"] == "VALID_REPLAY":
            for side, mapping in (("bid", book.level_bid), ("ask", book.level_ask)):
                top = row[f"best_{side}"]
                price = Decimal(top) if top is not None else None
                quote.update({f"best_{side}": price, f"{side}_size": mapping.get(price)})
        eligible = valid_bbo(quote)
        ofi_eligible = bool(eligible and prior_quote and row["kind"] == "delta"
                            and prior_quote["stream_epoch"] == row["stream_epoch"]
                            and row["input_ready_ts_ns"] - prior_quote["input_ready_ts_ns"] <= BOOK_GAP_NS)
        if row["reason"] not in {"duplicate", "before_snapshot"}:
            prior_quote = base if eligible else None
        current_updates = None
        if isinstance(message, dict) and (row["state"] == "VALID_REPLAY"
                                           or row["reason"] == "awaiting_delta_bridge"):
            current_updates = native_fields(message, book.protocol, row["kind"])
            if row["kind"] == "snapshot":
                level_origin.clear()
            for side, entries in zip(("bid", "ask"), current_updates[0], strict=True):
                for price, size in entries:
                    key = side, Decimal(price)
                    if Decimal(size):
                        level_origin[key] = (row["input_ready_ts_ns"], row["raw_ref"])
                    else:
                        level_origin.pop(key, None)
        if row["reason"] not in {"duplicate", "before_snapshot"}:
            state, reason = row["state"], row["reason"]
            if state == "VALID_REPLAY" and not eligible:
                state, reason = "PARTIAL", "ineligible_bbo"
            marker = (state, reason, row["stream_epoch"])
            gap = previous and base["input_ready_ts_ns"] - last["input_ready_ts_ns"] > BOOK_GAP_NS
            if previous and (marker != eligibility or gap):
                end = last if gap and eligibility[0] == "VALID_REPLAY" else base
                yield "quality_intervals", close_interval(previous, end)
                previous = None
            if previous is None:
                previous = {**base, "state": state, "reason": reason}
                eligibility = marker
            last = base
        if row["state"] == "VALID_REPLAY":
            checkpoint = seen_valid % stride == 0 or row["kind"] == "snapshot" or not eligible
            seen_valid += 1
            if eligible:
                yield "bbo", {**base, **quote, "kind": row["kind"],
                              "event_ts_ns": row["event_ts_ns"], "publish_ts_ns": row["publish_ts_ns"]}
            if checkpoint:
                yield "book_checkpoints", {**row, "bbo_eligible": eligible}
                for side, mapping in (("bid", book.level_bid), ("ask", book.level_ask)):
                    for rank, (price, quantity) in enumerate(levels(mapping, side == "bid"), 1):
                        observed, origin = level_origin[side, price]
                        yield "book_levels", {**base, "state_sha256": row["state_sha256"], "side": side,
                                              "level": rank, "price": price, "quantity": quantity,
                                              "level_observed_ready_ts_ns": observed,
                                              "level_observed_raw_ref": origin}
        elif row["state"] in {"INVALID", "RECOVERING"}:
            yield "book_checkpoints", {**row, "bbo_eligible": eligible}
        if current_updates is not None:
            pairs, (first, prev, cross) = current_updates
            for side, entries in zip(("bid", "ask"), pairs, strict=True):
                for price, size in entries:
                    yield output_table, {
                        **keys(row), "event_ts_ns": row["event_ts_ns"], "publish_ts_ns": row["publish_ts_ns"],
                        "ingest_seq": row["ingest_seq"], "kind": row["kind"], "state": row["state"],
                        "sequence": row["sequence"], "sequence_first": first, "sequence_previous": prev,
                        "cross_sequence": cross, "side": side, "price": Decimal(price), "absolute_size": Decimal(size),
                        "bbo_eligible": eligible, "ofi_eligible": ofi_eligible,
                    }
    if previous:
        yield "quality_intervals", close_interval(previous, last)


def close_interval(previous, end):
    return {**previous, "end_receive_ts_ns": max(previous["receive_ts_ns"], end["receive_ts_ns"]),
            "end_raw_ref": end["raw_ref"], "end_input_ready_ts_ns": end["input_ready_ts_ns"]}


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
