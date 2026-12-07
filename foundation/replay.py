"""Replay one connection into an immutable book checkpoint Parquet partition."""

import io
import json
from dataclasses import asdict
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

from .book import OrderBook
from .raw import canonical_json, digest, publish_file


CHECKPOINT_SCHEMA = pa.schema([
    ("raw_ref", pa.string()), ("connection_id", pa.string()), ("instrument_key", pa.string()),
    ("ingest_seq", pa.int64()), ("receive_ts_ns", pa.int64()), ("available_ts_ns", pa.int64()),
    ("event_ts_ns", pa.int64()), ("publish_ts_ns", pa.int64()), ("sequence", pa.int64()),
    ("kind", pa.string()), ("state", pa.string()), ("reason", pa.string()),
    ("state_sha256", pa.string()), ("best_bid", pa.string()), ("best_ask", pa.string()),
])


def checkpoint_rows(raw_stream, *, protocol, symbol, instrument_key, initial_snapshots=()):
    book = OrderBook(protocol, symbol)
    # This join follows native update IDs, not a total order of REST and WS clocks.
    for raw_ref, envelope, payload in _with_snapshots(initial_snapshots, raw_stream):
        kind = envelope["channel"]
        if kind not in {"snapshot", "delta", "boundary", "ws_raw"}:
            continue
        if envelope["instrument_key"] != instrument_key:
            raise ValueError("Replay cannot mix instrument identity versions")
        if kind == "boundary":
            event = book.reset("capture_boundary")
        else:
            try:
                message = json.loads(payload)
            except (ValueError, UnicodeError):
                message = None
            if kind == "ws_raw":
                if not isinstance(message, dict):
                    event = book.reset("malformed_frame")
                elif protocol == "bybit":
                    topic = message.get("topic")
                    if not isinstance(topic, str) or not topic.startswith("orderbook."):
                        continue
                    # The capture adds only one book depth per reconstruction stream.
                    event = book.apply(message, kind=message.get("type"))
                else:
                    message = message.get("data", message)
                    if not isinstance(message, dict) or message.get("e") != "depthUpdate":
                        continue
                    event = book.apply(message, kind="delta")
            else:
                event = book.apply(message, kind=kind)
        yield {
            "raw_ref": raw_ref, "connection_id": envelope["connection_id"],
            "instrument_key": instrument_key, "ingest_seq": envelope["ingest_seq"],
            "receive_ts_ns": envelope["local_receive_ts_ns"], "available_ts_ns": None,
            **asdict(event),
        }


def _with_snapshots(snapshots, raw_stream):
    for row in snapshots:
        if row[1]["channel"] != "snapshot":
            raise ValueError("Bootstrap stream must only contain REST snapshots")
        yield row
    yield from raw_stream


def write_checkpoints(rows, root, *, venue, market_type, max_rows, max_bytes):
    return write_partition(rows, CHECKPOINT_SCHEMA, root, venue=venue, market_type=market_type,
                           max_rows=max_rows, max_bytes=max_bytes)


def write_partition(rows, schema, root, *, venue, market_type, max_rows, max_bytes):
    """Publish one bounded result for one UTC receive date."""
    if max_rows <= 0 or max_bytes <= 0:
        raise ValueError("Positive Parquet storage limits are required")
    if venue not in {"binance", "bybit"} or market_type not in {"spot", "perpetual", "option"}:
        raise ValueError("Unknown partition identity")
    batch = []
    for row in rows:
        if len(batch) == max_rows:
            raise ValueError("Replay row limit exceeded")
        batch.append(row)
    if not batch:
        raise ValueError("No checkpoint rows")
    days = {datetime.fromtimestamp(item["receive_ts_ns"] // 1_000_000_000, timezone.utc).date()
            for item in batch}
    if len(days) != 1:
        raise ValueError("Replay publication requires one UTC receive date per partition")
    path = Path(root) / f"venue={venue}" / f"market_type={market_type}" / f"date={days.pop()}"
    path.mkdir(parents=True, exist_ok=True)
    data = io.BytesIO()
    pq.write_table(pa.Table.from_pylist(batch, schema=schema), data)
    content = data.getvalue()
    checksum = digest(content)
    output = path / f"{checksum}.parquet"
    used = sum(item.stat().st_size for item in Path(root).rglob("*.parquet"))
    if used + (0 if output.exists() else len(content)) > max_bytes:
        raise ValueError("Checkpoint storage quota exceeded")
    publish_file(output, content)
    hashed_rows = [
        {key: str(value) if isinstance(value, Decimal) else value for key, value in row.items()} for row in batch
    ]
    return output, digest(canonical_json(hashed_rows))


def summarize_checkpoints(path):
    with duckdb.connect() as db:
        return db.execute(
            """SELECT state, count(*) AS observations FROM read_parquet(?)
               GROUP BY state ORDER BY state""", [str(path)]
        ).fetchall()
