"""Replay one connection into an immutable book checkpoint Parquet partition."""

import io
import json
from dataclasses import asdict
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from itertools import chain
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

from .book import OrderBook
from .raw import QuotaExceeded, canonical_json, digest, publish_file


CHECKPOINT_SCHEMA = pa.schema([
    ("raw_ref", pa.string()), ("connection_id", pa.string()), ("instrument_key", pa.string()),
    ("ingest_seq", pa.int64()), ("receive_ts_ns", pa.int64()), ("available_ts_ns", pa.int64()),
    ("input_ready_ts_ns", pa.int64()),
    ("event_ts_ns", pa.int64()), ("publish_ts_ns", pa.int64()), ("sequence", pa.int64()),
    ("kind", pa.string()), ("state", pa.string()), ("reason", pa.string()),
    ("state_sha256", pa.string()), ("best_bid", pa.string()), ("best_ask", pa.string()),
])


def checkpoint_rows(raw_stream, *, protocol, symbol, instrument_key, initial_snapshots=()):
    for row, _, _ in replay_books(raw_stream, protocol=protocol, symbol=symbol,
                                  instrument_key=instrument_key, initial_snapshots=initial_snapshots):
        yield row


def book_message(protocol, kind, payload, *, expected_topic=None):
    try:
        message = json.loads(payload)
    except (ValueError, UnicodeError):
        return kind, None
    if kind != "ws_raw":
        return kind, message
    if not isinstance(message, dict):
        return kind, None
    if protocol == "bybit":
        topic = message.get("topic")
        if (not isinstance(topic, str) or not topic.startswith("orderbook.")
                or expected_topic is not None and topic != expected_topic):
            return None, None
        return message.get("type", "ws_raw"), message
    message = message.get("data", message)
    if not isinstance(message, dict) or message.get("e") != "depthUpdate":
        return None, None
    return "delta", message


def replay_books(raw_stream, *, protocol, symbol, instrument_key, initial_snapshots=()):
    book = OrderBook(protocol, symbol)
    input_ready = 0
    stream = iter(raw_stream)
    first = next(stream, None)
    stream_id = ((first[1]["run_id"], first[1]["source_id"], first[1]["connection_id"])
                 if first and "run_id" in first[1] else None)
    stream = chain((first,), stream) if first else ()
    epoch = first[1]["connection_id"] if first else None
    epoch_generation = 0
    # This join follows native update IDs, not a total order of REST and WS clocks.
    for bootstrap, (raw_ref, envelope, payload) in _with_snapshots(initial_snapshots, stream):
        if stream_id is not None:
            run, source, connection = stream_id
            if (envelope["run_id"], envelope["source_id"]) != (run, source) or (
                not bootstrap and envelope["connection_id"] != connection
            ):
                raise ValueError("Replay cannot mix capture streams")
        kind = envelope["channel"]
        if kind not in {"snapshot", "delta", "boundary", "ws_raw"}:
            continue
        if envelope["instrument_key"] != instrument_key:
            raise ValueError("Replay cannot mix instrument identity versions")
        # Buffered WS deltas can predate the REST snapshot's receipt. Their
        # native clocks stay intact and no derived state can precede its inputs.
        input_ready = max(input_ready, envelope["local_receive_ts_ns"])
        message = None
        if kind == "boundary":
            reason = payload.decode("utf-8", errors="replace") if len(payload) <= 64 else "capture_boundary"
            event = book.reset(reason)
        else:
            topics = envelope["provenance"].get("subscription", [])
            depth_topics = [topic for topic in topics if topic.startswith("orderbook.")]
            if len(depth_topics) > 1:
                raise ValueError("Replay cannot mix Bybit book depths")
            kind, message = book_message(protocol, kind, payload,
                                         expected_topic=depth_topics[0] if depth_topics else None)
            if not kind:
                continue
            event = book.apply(message, kind=kind)
        row = {
            "raw_ref": raw_ref, "connection_id": envelope["connection_id"],
            "instrument_key": instrument_key, "ingest_seq": envelope["ingest_seq"],
            "receive_ts_ns": envelope["local_receive_ts_ns"], "available_ts_ns": None,
            "input_ready_ts_ns": input_ready,
            "stream_epoch": f"{epoch or envelope['connection_id']}:{epoch_generation}",
            "input_role": "rest_bootstrap" if bootstrap else "stream",
            **asdict(event),
        }
        yield row, book, message
        if kind == "boundary" or event.state == "INVALID":
            epoch_generation += 1


def _with_snapshots(snapshots, raw_stream):
    for row in snapshots:
        if row[1]["channel"] != "snapshot":
            raise ValueError("Bootstrap stream must only contain REST snapshots")
        yield True, row
    for row in raw_stream:
        yield False, row


def write_checkpoints(rows, root, *, venue, market_type, max_rows, max_bytes):
    return write_partition(rows, CHECKPOINT_SCHEMA, root, venue=venue, market_type=market_type,
                           max_rows=max_rows, max_bytes=max_bytes)


class BoundedParquetBuffer(io.BytesIO):
    def __init__(self, limit):
        super().__init__()
        self.limit = limit

    def write(self, data):
        if self.tell() + len(data) > self.limit:
            raise QuotaExceeded("Parquet serialization exceeds its byte limit")
        return super().write(data)


def write_partition(rows, schema, root, *, venue, market_type, max_rows, max_bytes, day=None, store=None):
    """Publish one bounded result for one UTC receive date."""
    if max_rows <= 0 or max_bytes <= 0:
        raise ValueError("Positive Parquet storage limits are required")
    if (venue not in {"binance", "bybit", "derive"} or market_type not in {"spot", "perpetual", "option", "dated_future"}
            or venue == "derive" and market_type != "option"):
        raise ValueError("Unknown partition identity")
    batch = []
    for row in rows:
        if len(batch) == max_rows:
            raise ValueError("Replay row limit exceeded")
        batch.append(row)
    if not batch:
        raise ValueError("No checkpoint rows")
    if day is None:
        days = {datetime.fromtimestamp(item["receive_ts_ns"] // 1_000_000_000, timezone.utc).date()
                for item in batch}
        if len(days) != 1:
            raise ValueError("Replay publication requires one UTC receive date per partition")
        day = days.pop()
    path = Path(root) / f"venue={venue}" / f"market_type={market_type}" / f"date={day}"
    path.mkdir(parents=True, exist_ok=True)
    data = BoundedParquetBuffer(max_bytes)
    pq.write_table(pa.Table.from_pylist(batch, schema=schema), data)
    content = data.getvalue()
    checksum = digest(content)
    output = path / f"{checksum}.parquet"
    used = sum(item.stat().st_size for item in Path(root).rglob("*.parquet"))
    if used + (0 if output.exists() else len(content)) > max_bytes:
        raise ValueError("Checkpoint storage quota exceeded")
    if store is None:
        publish_file(output, content)
    else:
        store.publish_normalized(output, content)
    hashed_rows = [
        {key: str(value) if isinstance(value, Decimal) else value for key, value in row.items()} for row in batch
    ]
    return output, digest(canonical_json(hashed_rows))


def write_partitions(rows, schema, root, *, venue, market_type, max_rows, max_bytes,
                     partition_clock="receive_ts_ns", store=None):
    partitions = defaultdict(list)
    for index, row in enumerate(rows):
        if index == max_rows:
            raise ValueError("Normalized row limit exceeded")
        instant = row[partition_clock]
        if type(instant) is not int:
            raise ValueError("The partition clock is unknown")
        day = datetime.fromtimestamp(instant // 1_000_000_000, timezone.utc).date()
        partitions[day].append(row)
    return [
        write_partition(partitions[day], schema, root, venue=venue, market_type=market_type,
                        max_rows=max_rows, max_bytes=max_bytes, day=day, store=store)
        for day in sorted(partitions)
    ]


def summarize_checkpoints(path):
    with duckdb.connect() as db:
        return db.execute(
            """SELECT state, count(*) AS observations FROM read_parquet(?)
               GROUP BY state ORDER BY state""", [str(path)]
        ).fetchall()
