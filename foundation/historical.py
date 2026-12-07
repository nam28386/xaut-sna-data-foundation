"""Normalize an already checksum-verified Binance daily archive."""

import csv
from datetime import date
from decimal import Decimal
import io
import zipfile

import pyarrow as pa

from .archive import SourceError, daily_url, validate_archive
from .book import ns_timestamp
from .raw import digest
from .replay import write_partitions


DECIMAL = pa.decimal128(38, 18)
LINEAGE = [
    ("raw_ref", pa.string()), ("csv_line", pa.int64()), ("archive_sha256", pa.string()),
    ("instrument_key", pa.string()), ("timestamp_unit", pa.string()), ("event_ts_ns", pa.int64()),
    ("receive_ts_ns", pa.int64()), ("available_ts_ns", pa.int64()), ("native_quantity_unit", pa.string()),
]
BAR_SCHEMA = pa.schema(LINEAGE + [
    ("end_ts_ns", pa.int64()), ("interval", pa.string()), ("is_final", pa.bool_()),
    ("open", DECIMAL), ("high", DECIMAL), ("low", DECIMAL), ("close", DECIMAL),
    ("volume", DECIMAL), ("trade_count", pa.int64()), ("trade_source", pa.string()),
])
ARCHIVE_TRADE_SCHEMA = pa.schema(LINEAGE + [
    ("native_trade_id", pa.string()), ("native_id_scope", pa.string()), ("first_trade_id", pa.string()),
    ("last_trade_id", pa.string()), ("price", DECIMAL), ("quantity", DECIMAL),
    ("taker_side", pa.string()), ("aggregation", pa.string()),
])


def archive_records(envelope, raw_ref, payload, *, day, market, kind, max_rows, quantity_unit=None):
    provenance = envelope["provenance"]
    url, filename = daily_url(day, market, kind)
    if provenance["url"] != url or digest(payload) != provenance["archive_sha256"]:
        raise SourceError("CHECKSUM_MISMATCH")
    summary = validate_archive(payload, filename, day, market, kind, max_uncompressed=64_000_000, max_rows=max_rows)
    if summary["records"] != provenance["records"] or summary["timestamp_unit"] != provenance["timestamp_unit"]:
        raise SourceError("ARCHIVE_PROVENANCE_MISMATCH")
    unit = summary["timestamp_unit"]
    with zipfile.ZipFile(io.BytesIO(payload)) as archive, archive.open(filename + ".csv") as member:
        with io.TextIOWrapper(member, encoding="utf-8-sig", newline="") as file:
            for index, row in enumerate(csv.reader(file), 1):
                if index == 1 and not row[0].isdigit():
                    continue
                entry = {
                    "raw_ref": raw_ref, "csv_line": index, "archive_sha256": provenance["archive_sha256"],
                    "instrument_key": envelope["instrument_key"], "timestamp_unit": unit,
                    "receive_ts_ns": None, "available_ts_ns": None, "native_quantity_unit": quantity_unit,
                }
                if kind == "klines":
                    opening, high, low, close, volume = map(Decimal, row[1:6])
                    entry.update(
                        event_ts_ns=ns_timestamp(int(row[0]), unit),
                        end_ts_ns=ns_timestamp(int(row[6]) + 1, unit),
                        interval="1m", is_final=True, open=opening, high=high, low=low, close=close,
                        volume=volume, trade_count=int(row[8]), trade_source="binance_native_kline",
                    )
                else:
                    if not 0 <= int(row[3]) <= int(row[4]):
                        raise SourceError("PAYLOAD_INVALID")
                    entry.update(
                        event_ts_ns=ns_timestamp(int(row[5]), unit), native_trade_id=row[0],
                        native_id_scope="binance_archive_aggTrade", first_trade_id=row[3], last_trade_id=row[4],
                        price=Decimal(row[1]), quantity=Decimal(row[2]),
                        taker_side="SELL" if row[6].lower() == "true" else "BUY", aggregation="aggregate",
                    )
                yield entry


def normalize_daily(store, *, day: date, market, kind, instrument_key, max_rows, quantity_unit=None):
    run_id = f"binance:{market}:{kind}:{day.isoformat()}"
    objects = list(store.iter_stream(run_id, "binance_archive", "https_daily"))
    if len(objects) != 1 or objects[0][1]["instrument_key"] != instrument_key:
        raise ValueError("A checksum-validated archive with matching instrument lineage is required")
    raw_ref, envelope, payload = objects[0]
    rows = archive_records(envelope, raw_ref, payload, day=day, market=market, kind=kind,
                           max_rows=max_rows, quantity_unit=quantity_unit)
    table = "bars" if kind == "klines" else "trades"
    schema = BAR_SCHEMA if kind == "klines" else ARCHIVE_TRADE_SCHEMA
    # Keep trades from a daily archive distinct from WebSocket tape.
    root = store.root.parent / "normalized" / "historical" / table
    return write_partitions(rows, schema, root, venue="binance", market_type=market, max_rows=max_rows,
                            max_bytes=store.quota_bytes, partition_clock="event_ts_ns", store=store)


def reconcile_bars(bars, trades, *, aggregation):
    """Compare only matching native units and an explicitly selected tape type."""
    import duckdb

    if aggregation not in {"aggregate", "individual"}:
        raise ValueError("Choose exactly one trade aggregation scope")
    with duckdb.connect() as db:
        cursor = db.execute("""
            WITH tape AS (
                SELECT instrument_key, native_quantity_unit,
                       (event_ts_ns // 60000000000) * 60000000000 AS minute_ns,
                       count(*) AS records, sum(quantity) AS quantity,
                       count(DISTINCT native_id_scope) AS id_scopes,
                       count(DISTINCT native_trade_id) AS distinct_ids
                FROM read_parquet(?) WHERE aggregation = ? AND native_quantity_unit IS NOT NULL
                GROUP BY ALL
            ), bar AS (
                SELECT * FROM read_parquet(?) WHERE interval = '1m' AND is_final
                      AND native_quantity_unit IS NOT NULL
            )
            SELECT bar.instrument_key, bar.event_ts_ns, bar.native_quantity_unit, bar.volume AS bar_volume,
                   tape.quantity AS trade_volume, tape.records AS tape_records,
                   bar.volume - tape.quantity AS volume_delta,
                   CASE WHEN ? = 'individual' THEN bar.trade_count - tape.records ELSE NULL END AS count_delta
            FROM bar JOIN tape ON tape.instrument_key = bar.instrument_key AND tape.minute_ns = bar.event_ts_ns
                AND tape.native_quantity_unit = bar.native_quantity_unit
            WHERE tape.id_scopes = 1 AND tape.records = tape.distinct_ids
            ORDER BY bar.instrument_key, bar.event_ts_ns
        """, [str(trades), aggregation, str(bars), aggregation])
        columns = [entry[0] for entry in cursor.description]
        return [dict(zip(columns, row, strict=True)) for row in cursor.fetchall()]
