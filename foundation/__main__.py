"""Run bounded XAUT acquisition or audit commands."""

import argparse
import asyncio
from datetime import date
import json
from pathlib import Path
from time import time_ns
from uuid import uuid4
import subprocess

import httpx

from .archive import SourceError, fetch_daily, get_public
from .capture import collect, collect_sources
from .depth import write_depth
from .derive import sample_option
from .derivatives import SCHEMAS, rows as derivative_rows
from .discovery import discover, discover_binance, instrument_rows, option_topics
from .historical import normalize_daily, reconcile_bars
from .raw import RawStore, Record
from .replay import summarize_checkpoints, write_partitions
from .trades import TRADE_SCHEMA, trade_rows


ROOT = Path(__file__).resolve().parents[1]


def parser_for_foundation():
    parser = argparse.ArgumentParser(description="Thu thập, lưu trữ và phát lại dữ liệu XAUT có giới hạn.")
    commands = parser.add_subparsers(dest="command", required=True)
    archive = commands.add_parser("backfill", help="Xác minh và lưu một archive Binance theo ngày UTC.")
    archive.add_argument("--day", type=date.fromisoformat, required=True)
    archive.add_argument("--market", choices=("spot", "perpetual"), required=True)
    archive.add_argument("--kind", choices=("klines", "aggTrades"), required=True)
    historical = commands.add_parser("normalize-history", help="Xuất Parquet lịch sử từ ZIP đã xác minh.")
    historical.add_argument("--day", type=date.fromisoformat, required=True)
    historical.add_argument("--market", choices=("spot", "perpetual"), required=True)
    historical.add_argument("--kind", choices=("klines", "aggTrades"), required=True)
    historical.add_argument("--quantity-unit")
    discovery = commands.add_parser("discover", help="Khám phá metadata Bybit và lưu từng trang thô.")
    discovery.add_argument("--venue", choices=("binance", "bybit"), default="bybit")
    discovery.add_argument("--category", choices=("spot", "perpetual", "linear", "inverse", "option"), required=True)
    sample = commands.add_parser("sample-rest", help="Lưu phản hồi thô cho một endpoint đã cấu hình.")
    sample.add_argument("--rest-id", required=True)
    derive = commands.add_parser("sample-derive-option", help="Lưu metadata và ticker Derive của một mã XAUT.")
    derive.add_argument("--symbol", required=True)
    multi = commands.add_parser("collect-streams", help="Thu song song các topic đã cấu hình.")
    multi.add_argument("--streams", type=Path, required=True)
    multi.add_argument("--seconds", type=int, default=60)
    multi.add_argument("--max-messages", type=int, default=10_000)
    multi.add_argument("--max-reconnects", type=int, default=1)
    multi.add_argument("--allow-soak", action="store_true")
    capture = commands.add_parser("collect", help="Lưu các frame WS thô của đúng một topic công khai.")
    capture.add_argument("--source", required=True)
    capture.add_argument("--topic", required=True)
    capture.add_argument("--discovery-run")
    capture.add_argument("--seconds", type=int, default=60)
    capture.add_argument("--max-messages", type=int, default=10_000)
    replay = commands.add_parser("replay", help="Phát lại và ghi Parquet checkpoint cho một kết nối.")
    replay.add_argument("--snapshot-connection-id")
    replay.add_argument("--checkpoint-stride", type=int, default=100)
    trades = commands.add_parser("normalize-trades", help="Chuẩn hóa các giao dịch từ một kết nối raw.")
    trades.add_argument("--quantity-unit")
    state = commands.add_parser("normalize-state", help="Chuẩn hóa futures, liquidations hoặc option chain.")
    state.add_argument("--table", choices=("futures_state", "liquidations", "option_chain"), required=True)
    state.add_argument("--quantity-unit")
    state.add_argument("--discovery-run")
    for command in (replay, trades, state):
        command.add_argument("--run-id", required=True)
        command.add_argument("--source", required=True)
        command.add_argument("--connection-id", required=True)
        command.add_argument("--protocol", choices=("binance_spot", "binance_usdm", "bybit"), required=True)
        command.add_argument("--symbol", required=True)
        command.add_argument("--market", choices=("spot", "perpetual", "option", "dated_future"), required=True)
    audit = commands.add_parser("audit", help="Đếm checkpoint theo trạng thái bằng DuckDB.")
    audit.add_argument("--parquet", type=Path, required=True)
    compare = commands.add_parser("reconcile-bars", help="Đối chiếu M1 với đúng một tape có chung đơn vị.")
    compare.add_argument("--bars", type=Path, required=True)
    compare.add_argument("--trades", type=Path, required=True)
    compare.add_argument("--aggregation", choices=("individual", "aggregate"), required=True)
    for command in (archive, historical, discovery, sample, derive, capture, multi, replay, trades, state):
        command.add_argument("--root", type=Path, required=True)
        if command not in (discovery, derive, multi):
            command.add_argument("--instrument-key", required=True)
        command.add_argument("--storage-authorized", action="store_true", required=True)
        command.add_argument("--quota-mib", type=int, required=True)
        command.add_argument("--quota-root", type=Path)
        command.add_argument("--retention-policy", required=True)
    return parser


def configured_stream(store, source, topic, instrument_key, discovery_run=None):
    configured = json.loads((ROOT / "configs" / "connectivity.json").read_text())["websocket"]
    spec = next((item for item in configured if item["id"] == source), None)
    if spec is None:
        raise ValueError("Nguồn chưa có trong cấu hình.")
    allowed = spec["topics"]
    if source == "bybit_option_ws":
        if not discovery_run:
            raise ValueError("Cần phiên khám phá metadata mới cho topic quyền chọn.")
        allowed = option_topics(store, discovery_run, instrument_key)
    if topic not in allowed:
        raise ValueError("Topic chưa có trong cấu hình hoặc metadata hiện hành.")
    return {**spec, "topics": [topic]}


def partition_paths(values):
    return [{"path": str(path), "rows_sha256": checksum} for path, checksum in values]


def run(args):
    if args.command == "audit":
        return {"checkpoint_states": summarize_checkpoints(args.parquet.resolve(strict=True))}
    if args.command == "reconcile-bars":
        return {"comparable_intervals": reconcile_bars(
            args.bars.resolve(strict=True), args.trades.resolve(strict=True), aggregation=args.aggregation,
        )}
    quota = args.quota_mib * 1024 * 1024
    store = RawStore(args.root, namespace="real", quota_bytes=quota, chunk_bytes=min(quota, 16 * 1024 * 1024),
                     permission_status="authorized", retention_policy=args.retention_policy, quota_root=args.quota_root)
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    if args.command == "sample-derive-option":
        with httpx.Client(follow_redirects=False) as client:
            result = sample_option(client, store, symbol=args.symbol, code_revision=revision)
        for table in result["tables"].values():
            table["partitions"] = partition_paths(table["partitions"])
        return result
    if args.command == "discover":
        with httpx.Client(follow_redirects=False) as client:
            if args.venue == "binance":
                if args.category not in {"spot", "perpetual"}:
                    raise ValueError("Binance hỗ trợ khám phá spot và USD-M.")
                result = discover_binance(client, store, market=args.category, code_revision=revision)
            else:
                result = discover(client, store, category=args.category, code_revision=revision)
        result["partitions"] = {market: partition_paths(paths) for market, paths in result["partitions"].items()}
        return result
    if args.command == "sample-rest":
        entries = json.loads((ROOT / "configs" / "connectivity.json").read_text())["rest"]
        entry = next((item for item in entries if item["id"] == args.rest_id and item["method"] == "GET"
                      and item["kind"] == "json"), None)
        if entry is None:
            raise ValueError("Cần ID REST JSON trong danh mục bổ sung.")
        with httpx.Client(follow_redirects=False) as client:
            payload = get_public(client, entry["url"], min(8_000_000, store.chunk_bytes // 2))
        run_id, connection = uuid4().hex, uuid4().hex
        checksum = store.append([Record(
            run_id, entry["id"], connection, "rest_json", args.instrument_key, 0, time_ns(),
            payload, {}, {"endpoint": entry["url"]},
        )], code_revision=revision)
        return {"source_id": entry["id"], "run_id": run_id, "connection_id": connection, "raw_chunk": checksum}
    if args.command == "normalize-history":
        result = normalize_daily(
            store, day=args.day, market=args.market, kind=args.kind, instrument_key=args.instrument_key,
            max_rows=1_000_000, quantity_unit=args.quantity_unit,
        )
        return {"partitions": partition_paths(result)}
    if args.command == "collect-streams":
        requested = json.loads(args.streams.read_text())
        if not isinstance(requested, list) or not 1 <= len(requested) <= 8:
            raise ValueError("Cần từ 1 đến 8 cấu hình stream.")
        streams = [
            (configured_stream(store, item["source"], item["topic"], item["instrument_key"],
                               item.get("discovery_run")), item["instrument_key"]) for item in requested
        ]
        return asyncio.run(collect_sources(
            streams, store, code_revision=revision, seconds=args.seconds, max_messages=args.max_messages,
            max_reconnects=args.max_reconnects, allow_soak=args.allow_soak,
        ))
    if args.command == "backfill":
        with httpx.Client(follow_redirects=False) as client:
            return fetch_daily(
                client, store, day=args.day, market=args.market, kind=args.kind,
                instrument_key=args.instrument_key, code_revision=revision,
                max_download=min(8_000_000, store.chunk_bytes // 2), max_uncompressed=64_000_000,
                max_rows=1_000_000,
            )
    if args.command == "collect":
        if not 60 <= args.seconds <= 120:
            raise ValueError("Dùng collect-streams --allow-soak cho phép thử 900 giây.")
        spec = configured_stream(store, args.source, args.topic, args.instrument_key, args.discovery_run)
        return asyncio.run(collect(
            spec, store, instrument_key=args.instrument_key, code_revision=revision,
            seconds=args.seconds, max_messages=args.max_messages,
        ))
    events = store.iter_stream(args.run_id, args.source, args.connection_id)
    venue = "bybit" if args.protocol == "bybit" else "binance"
    if args.command == "normalize-trades":
        rows = trade_rows(
            events, protocol=args.protocol, symbol=args.symbol, instrument_key=args.instrument_key,
            quantity_unit=args.quantity_unit, max_trades=50_000,
        )
        table = "option_trades" if args.market == "option" else "trades"
        partitions = write_partitions(
            rows, TRADE_SCHEMA, store.root.parent / "normalized" / table, venue=venue,
            market_type=args.market, max_rows=50_000, max_bytes=quota, store=store,
        )
        return {"partitions": partition_paths(partitions)}
    if args.command == "normalize-state":
        metadata = None
        if args.discovery_run:
            metadata = next((row for row in instrument_rows(store, args.discovery_run)
                             if row["instrument_key"] == args.instrument_key), None)
            if metadata is None:
                raise ValueError("Không tìm thấy đúng phiên bản metadata.")
        rows = derivative_rows(
            events, table=args.table, protocol=args.protocol, symbol=args.symbol,
            instrument_key=args.instrument_key, quantity_unit=args.quantity_unit, metadata=metadata,
        )
        partitions = write_partitions(
            rows, SCHEMAS[args.table], store.root.parent / "normalized" / args.table, venue=venue,
            market_type=args.market, max_rows=50_000, max_bytes=quota, store=store,
        )
        return {"partitions": partition_paths(partitions)}
    snapshots = ()
    if args.snapshot_connection_id:
        snapshots = store.iter_stream(args.run_id, args.source, args.snapshot_connection_id)
    paths = write_depth(
        events, snapshots, store, protocol=args.protocol, symbol=args.symbol, instrument_key=args.instrument_key,
        market_type=args.market, stride=args.checkpoint_stride, max_rows=250_000,
    )
    output = {"tables": {table: partition_paths(partitions) for table, partitions in paths.items()}}
    checkpoints = paths.get("book_checkpoints", [])
    if len(checkpoints) == 1:
        path, checksum = checkpoints[0]
        output.update(path=str(path), replay_sha256=checksum, checkpoint_states=summarize_checkpoints(path))
    return output


def main():
    parser = parser_for_foundation()
    try:
        output = run(parser.parse_args())
    except SourceError as exc:
        parser.exit(1, json.dumps({"state": exc.state, "status": exc.status}) + "\n")
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Lỗi: {exc}\n")
    print(json.dumps(output, ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
