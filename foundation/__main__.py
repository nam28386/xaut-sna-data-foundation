"""Run bounded XAUT acquisition or audit commands."""

import argparse
import asyncio
from datetime import date
import json
from pathlib import Path
import subprocess

import httpx

from .archive import SourceError, fetch_daily
from .capture import collect
from .raw import RawStore
from .replay import checkpoint_rows, summarize_checkpoints, write_checkpoints, write_partition
from .trades import TRADE_SCHEMA, trade_rows


ROOT = Path(__file__).resolve().parents[1]


def parser_for_foundation():
    parser = argparse.ArgumentParser(description="Thu thập, lưu trữ và phát lại dữ liệu XAUT có giới hạn.")
    commands = parser.add_subparsers(dest="command", required=True)
    archive = commands.add_parser("backfill", help="Xác minh và lưu một archive Binance theo ngày UTC.")
    archive.add_argument("--day", type=date.fromisoformat, required=True)
    archive.add_argument("--market", choices=("spot", "perpetual"), required=True)
    archive.add_argument("--kind", choices=("klines", "aggTrades"), required=True)
    capture = commands.add_parser("collect", help="Lưu các frame WS thô của đúng một topic công khai.")
    capture.add_argument("--source", required=True)
    capture.add_argument("--topic", required=True)
    capture.add_argument("--seconds", type=int, default=60)
    capture.add_argument("--max-messages", type=int, default=10_000)
    replay = commands.add_parser("replay", help="Phát lại và ghi Parquet checkpoint cho một kết nối.")
    replay.add_argument("--snapshot-connection-id")
    trades = commands.add_parser("normalize-trades", help="Chuẩn hóa các giao dịch từ một kết nối raw.")
    trades.add_argument("--quantity-unit")
    for command in (replay, trades):
        command.add_argument("--run-id", required=True)
        command.add_argument("--source", required=True)
        command.add_argument("--connection-id", required=True)
        command.add_argument("--protocol", choices=("binance_spot", "binance_usdm", "bybit"), required=True)
        command.add_argument("--symbol", required=True)
        command.add_argument("--market", choices=("spot", "perpetual", "option"), required=True)
    audit = commands.add_parser("audit", help="Đếm checkpoint theo trạng thái bằng DuckDB.")
    audit.add_argument("--parquet", type=Path, required=True)
    for command in (archive, capture, replay, trades):
        command.add_argument("--root", type=Path, required=True)
        command.add_argument("--instrument-key", required=True)
        command.add_argument("--storage-authorized", action="store_true", required=True)
        command.add_argument("--quota-mib", type=int, required=True)
        command.add_argument("--retention-policy", required=True)
    return parser


def run(args):
    if args.command == "audit":
        return {"checkpoint_states": summarize_checkpoints(args.parquet.resolve(strict=True))}
    quota = args.quota_mib * 1024 * 1024
    store = RawStore(args.root, namespace="real", quota_bytes=quota, chunk_bytes=min(quota, 16 * 1024 * 1024),
                     permission_status="authorized", retention_policy=args.retention_policy)
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    if args.command == "backfill":
        with httpx.Client(follow_redirects=False) as client:
            return fetch_daily(
                client, store, day=args.day, market=args.market, kind=args.kind,
                instrument_key=args.instrument_key, code_revision=revision,
                max_download=min(8_000_000, store.chunk_bytes // 2), max_uncompressed=64_000_000,
                max_rows=1_000_000,
            )
    if args.command == "collect":
        configured = json.loads((ROOT / "configs" / "connectivity.json").read_text())["websocket"]
        spec = next((item for item in configured if item["id"] == args.source), None)
        if spec is None or args.topic not in spec["topics"]:
            raise ValueError("Nguồn hoặc topic chưa có trong cấu hình kiểm thử.")
        return asyncio.run(collect(
            {**spec, "topics": [args.topic]}, store, instrument_key=args.instrument_key, code_revision=revision,
            seconds=args.seconds, max_messages=args.max_messages,
        ))
    events = store.iter_stream(args.run_id, args.source, args.connection_id)
    venue = "bybit" if args.protocol == "bybit" else "binance"
    if args.command == "normalize-trades":
        rows = trade_rows(
            events, protocol=args.protocol, symbol=args.symbol, instrument_key=args.instrument_key,
            quantity_unit=args.quantity_unit, max_trades=50_000,
        )
        path, normalization_hash = write_partition(
            rows, TRADE_SCHEMA, store.root.parent / "normalized" / "trades", venue=venue,
            market_type=args.market, max_rows=50_000, max_bytes=quota,
        )
        return {"path": str(path), "normalization_sha256": normalization_hash}
    snapshots = ()
    if args.snapshot_connection_id:
        snapshots = store.iter_stream(args.run_id, args.source, args.snapshot_connection_id)
    rows = checkpoint_rows(
        events, protocol=args.protocol, symbol=args.symbol, instrument_key=args.instrument_key,
        initial_snapshots=snapshots,
    )
    path, replay_hash = write_checkpoints(
        rows, store.root.parent / "normalized" / "book_checkpoints", venue=venue,
        market_type=args.market, max_rows=10_001, max_bytes=quota,
    )
    return {"path": str(path), "replay_sha256": replay_hash, "checkpoint_states": summarize_checkpoints(path)}


def main():
    parser = parser_for_foundation()
    try:
        output = run(parser.parse_args())
    except SourceError as exc:
        parser.exit(1, json.dumps({"state": exc.state, "status": exc.status}) + "\n")
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Lỗi: {exc}\n")
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
