"""Synthetic acquisition, restart, replay and SQL integration tests."""

import asyncio
from datetime import date
from decimal import Decimal
from hashlib import sha256
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zipfile

import httpx
import duckdb

from foundation.archive import SourceError, daily_url, fetch_daily, validate_archive
from foundation.book import OrderBook, ns_timestamp
from foundation.capture import collect
from foundation.raw import RawStore, Record
from foundation.replay import checkpoint_rows, summarize_checkpoints, write_checkpoints, write_partition
from foundation.trades import TRADE_SCHEMA, trade_rows


KEY = "binance:spot:XAUTUSDT:fixture-v1"
RECEIVE = 1_767_225_600_000_000_000


def raw_store(root, quota=2_000_000, chunk=100_000):
    return RawStore(root, namespace="synthetic", quota_bytes=quota, chunk_bytes=chunk,
                    permission_status="synthetic_fixture", retention_policy="temporary")


def frame(seq, channel, data):
    return Record("fixture", "binance_spot", "conn", channel, KEY, seq, RECEIVE + seq,
                  json.dumps(data).encode(), {}, {"fixture": True})


def snapshot():
    return {"lastUpdateId": 10, "bids": [["9", "1"], ["8", "2"]], "asks": [["11", "1"]]}


def delta(first, last, bids=(), *, previous=None, symbol="XAUTUSDT"):
    return {"e": "depthUpdate", "s": symbol, "U": first, "u": last, "pu": previous,
            "b": list(bids), "a": [], "E": 1767225600000}


class BookTest(unittest.TestCase):
    def test_spot_deletes_and_quarantines_gap_then_resync(self):
        book = OrderBook("binance_spot", "XAUTUSDT")
        self.assertEqual(book.apply(snapshot(), kind="snapshot").state, "RECOVERING")
        self.assertEqual(book.apply(delta(9, 10), kind="delta").reason, "before_snapshot")
        applied = book.apply(delta(10, 11, [["9", "0"]]), kind="delta")
        self.assertEqual((applied.state, applied.best_bid, applied.best_ask), ("VALID_REPLAY", "8", "11"))
        self.assertEqual(book.apply(delta(10, 11), kind="delta").reason, "duplicate")
        self.assertEqual(book.apply(delta(13, 13), kind="delta").reason, "update_gap")
        self.assertEqual(book.apply(delta(14, 14), kind="delta").reason, "snapshot_required")
        book.apply({**snapshot(), "lastUpdateId": 14}, kind="snapshot")
        self.assertEqual(book.apply(delta(15, 15), kind="delta").state, "VALID_REPLAY")

    def test_binance_usdm_checks_bridge_and_previous_update(self):
        book = OrderBook("binance_usdm", "XAUTUSDT")
        book.apply(snapshot(), kind="snapshot")
        self.assertEqual(book.apply(delta(9, 10, previous=8), kind="delta").state, "VALID_REPLAY")
        self.assertEqual(book.apply(delta(13, 13, previous=10), kind="delta").state, "VALID_REPLAY")
        self.assertEqual(book.apply(delta(14, 14, previous=12), kind="delta").reason, "previous_update_gap")

    def test_bybit_snapshot_restart_and_skip_are_distinct(self):
        book = OrderBook("bybit", "XAUTUSDT")

        def message(kind, seq, bids):
            return {"type": kind, "ts": 60, "data": {"s": "XAUTUSDT", "u": seq, "b": bids, "a": [["11", "1"]]}}

        self.assertEqual(book.apply(message("snapshot", 10, [["9", "1"]]), kind="snapshot").state, "VALID_REPLAY")
        update = message("delta", 15, [["9", "0"]])
        self.assertIsNone(book.apply(update, kind="delta").best_bid)
        self.assertEqual(book.apply(update, kind="delta").reason, "duplicate")
        self.assertEqual(book.apply(message("delta", 1, []), kind="delta").reason, "restart_requires_snapshot")
        self.assertEqual(book.apply(message("snapshot", 1, [["8", "1"]]), kind="snapshot").best_bid, "8")

    def test_wrong_asset_crossed_and_negative_levels_invalidate(self):
        tests = [
            (delta(11, 11, symbol="XAUUSDT"), "invalid_native_message"),
            (delta(11, 11, [["11", "1"]]), "crossed_or_locked_book"),
            (delta(11, 11, [["9", "-1"]]), "invalid_native_message"),
        ]
        for message, expected in tests:
            book = OrderBook("binance_spot", "XAUTUSDT")
            book.apply(snapshot(), kind="snapshot")
            invalid = book.apply(message, kind="delta")
            self.assertEqual(invalid.reason, expected)
            self.assertIsNone(invalid.state_sha256)
            self.assertIsNone(book.last)

    def test_explicit_timestamp_units_and_unknown(self):
        self.assertEqual(ns_timestamp(1, "ms"), 1_000_000)
        self.assertEqual(ns_timestamp(2, "us"), 2_000)
        self.assertEqual(ns_timestamp(3, "ns"), 3)
        self.assertIsNone(ns_timestamp(None, "ns"))


class StorageTest(unittest.TestCase):
    def test_restart_idempotent_replay_queries_real_parquet(self):
        with TemporaryDirectory() as temporary:
            store = raw_store(temporary)
            records = [frame(0, "snapshot", snapshot()), frame(1, "delta", delta(11, 11)),
                       frame(2, "delta", delta(13, 13))]
            checksum = store.append(records, code_revision="fixture-rev")
            reopened = raw_store(temporary)
            self.assertEqual(reopened.append(records, code_revision="fixture-rev"), checksum)
            hashes = []
            for _ in range(2):
                raw = reopened.iter_stream("fixture", "binance_spot", "conn")
                rows = checkpoint_rows(raw, protocol="binance_spot", symbol="XAUTUSDT", instrument_key=KEY)
                path, replay_hash = write_checkpoints(
                    rows, Path(temporary) / "synthetic" / "normalized", venue="binance", market_type="spot",
                    max_rows=10, max_bytes=100_000,
                )
                hashes.append((path, replay_hash))
            self.assertEqual(hashes[0], hashes[1])
            self.assertEqual(summarize_checkpoints(path), [("INVALID", 1), ("RECOVERING", 1), ("VALID_REPLAY", 1)])
            with self.assertRaisesRegex(ValueError, "overlap"):
                reopened.append([frame(0, "snapshot", {})], code_revision="fixture-rev")
            (store.root / (checksum + ".jsonl.gz")).write_bytes(b"corruption")
            with self.assertRaisesRegex(ValueError, "checksum"):
                list(reopened.iter_stream("fixture", "binance_spot", "conn"))

    def test_quota_and_real_permission_are_enforced(self):
        with TemporaryDirectory() as temporary:
            constrained = raw_store(temporary, quota=100, chunk=100)
            with self.assertRaisesRegex(ValueError, "chunk limit"):
                constrained.append([frame(0, "snapshot", snapshot())], code_revision="fixture-rev")
            self.assertEqual(list(constrained.root.glob("*.jsonl.gz")), [])
            with self.assertRaisesRegex(ValueError, "authorization"):
                RawStore(temporary, namespace="real", quota_bytes=100, chunk_bytes=100,
                         permission_status="unknown", retention_policy="temporary")
            with self.assertRaisesRegex(ValueError, "outside"):
                RawStore(Path.cwd(), namespace="real", quota_bytes=100, chunk_bytes=100,
                         permission_status="authorized", retention_policy="temporary")


class ArchiveTest(unittest.TestCase):
    def test_perpetual_klines_reject_duplicate_time(self):
        day = date(2026, 1, 1)
        _, filename = daily_url(day, "perpetual", "klines")
        candle = "1767225600000,9,10,8,9,12,1767225659999,108,1,12,108,0\n"
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as archive:
            archive.writestr(filename + ".csv", candle * 2)
        with self.assertRaisesRegex(SourceError, "DUPLICATE_OR_UNORDERED"):
            validate_archive(data.getvalue(), filename, day, "perpetual", "klines",
                             max_uncompressed=1000, max_rows=10)

    def test_verified_fixture_archive_restarts_without_download(self):
        day = date(2026, 1, 1)
        url, filename = daily_url(day, "spot", "aggTrades")
        contents = io.BytesIO()
        with zipfile.ZipFile(contents, "w") as archive:
            archive.writestr(filename + ".csv",
                             "123,9.01,3.1,100,102,1767225600000000,true,true\n"
                             "124,9.02,1.2,103,103,1767225600000001,false,true\n")
        archive_bytes = contents.getvalue()
        checksum = sha256(archive_bytes).hexdigest()
        calls = []

        def respond(request):
            calls.append(str(request.url))
            body = (f"{checksum}  {filename}.zip\n".encode()
                    if str(request.url).endswith(".CHECKSUM") else archive_bytes)
            return httpx.Response(200, content=body)

        with TemporaryDirectory() as temporary, httpx.Client(transport=httpx.MockTransport(respond)) as client:
            for _ in range(2):
                result = fetch_daily(
                    client, raw_store(temporary), day=day, market="spot", kind="aggTrades",
                    instrument_key=KEY, code_revision="fixture-rev",
                    max_download=20_000, max_uncompressed=20_000, max_rows=10,
                )
                self.assertEqual(result["timestamp_unit"], "us")
                self.assertEqual(result["archive_sha256"], checksum)
                self.assertEqual(result["taker_side_counts"], {"BUY": 1, "SELL": 1})
                self.assertIsNone(result["historical_available_ts_ns"])
            self.assertEqual(calls, [url + ".CHECKSUM", url])

    def test_checksum_mismatch_leaves_no_committed_raw(self):
        day = date(2026, 1, 1)
        _, filename = daily_url(day, "perpetual", "klines")

        def respond(request):
            data = f"{'1' * 64}  {filename}.zip\n".encode() if str(request.url).endswith(".CHECKSUM") else b"bad"
            return httpx.Response(200, content=data)

        with TemporaryDirectory() as temporary, httpx.Client(transport=httpx.MockTransport(respond)) as client:
            store = raw_store(temporary)
            with self.assertRaisesRegex(SourceError, "CHECKSUM_MISMATCH"):
                fetch_daily(client, store, day=day, market="perpetual", kind="klines",
                            instrument_key=KEY, code_revision="fixture-rev", max_download=20, max_uncompressed=20,
                            max_rows=10)
            self.assertEqual(list(store.root.glob("*.jsonl.gz")), [])


class TradeTest(unittest.TestCase):
    def test_scope_quantity_and_clock_survive_parquet_round_trip(self):
        native = {"e": "trade", "s": "XAUTUSDT", "T": 1767225600000, "E": 1767225600001,
                  "p": "9.000000000000001001", "q": "2.000001", "t": 17, "m": True}
        aggregate = {**native, "e": "aggTrade", "a": 17, "m": False}
        with TemporaryDirectory() as temporary:
            store = raw_store(temporary)
            store.append([frame(0, "ws_raw", native), frame(1, "ws_raw", native), frame(2, "ws_raw", aggregate)],
                         code_revision="fixture")
            rows = trade_rows(store.iter_stream("fixture", "binance_spot", "conn"), protocol="binance_spot",
                              symbol="XAUTUSDT", instrument_key=KEY, quantity_unit=None, max_trades=10)
            path, _ = write_partition(
                rows, TRADE_SCHEMA, Path(temporary) / "synthetic" / "trades", venue="binance",
                market_type="spot", max_rows=10, max_bytes=100_000,
            )
            with duckdb.connect() as db:
                actual = db.execute("""SELECT aggregation, taker_side, price, native_quantity_unit, available_ts_ns
                                      FROM read_parquet(?) ORDER BY aggregation""", [str(path)]).fetchall()
        price = Decimal("9.000000000000001001")
        self.assertEqual(actual, [("aggregate", "BUY", price, None, None),
                                  ("individual", "SELL", price, None, None)])


class WebSocketFixture:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return False

    async def send(self, message):
        self.subscription = json.loads(message)

    async def recv(self):
        await asyncio.sleep(0)
        return b'{"result":null,"id":1}'


class CaptureTest(unittest.IsolatedAsyncioTestCase):
    async def test_snapshot_http_and_ws_are_separate_streams_then_replayed(self):
        class DepthFixture(WebSocketFixture):
            async def recv(self):
                return json.dumps(delta(11, 11, [["9", "0"]]))

        def respond(request):
            self.assertEqual(request.url.host, "data-api.binance.vision")
            return httpx.Response(200, json=snapshot())

        spec = {"id": "binance_spot_ws", "url": "wss://data-stream.binance.vision/ws",
                "topics": ["xautusdt@depth@100ms"], "venue": "binance"}
        client = httpx.AsyncClient(transport=httpx.MockTransport(respond))
        with TemporaryDirectory() as temporary, patch("foundation.capture.connect", return_value=DepthFixture()), \
                patch("foundation.capture.httpx.AsyncClient", return_value=client):
            store = raw_store(temporary)
            result = await collect(spec, store, seconds=60, max_messages=1, instrument_key=KEY, code_revision="fixture")
            run_id = result["run_id"]
            raw = store.iter_stream(run_id, spec["id"], result["connection_id"])
            rest_id = result["snapshot"]["connection_id"]
            rest = store.iter_stream(run_id, spec["id"], rest_id)
            output = list(checkpoint_rows(
                raw, protocol="binance_spot", symbol="XAUTUSDT", instrument_key=KEY, initial_snapshots=rest,
            ))
        self.assertNotEqual(rest_id, result["connection_id"])
        self.assertEqual(output[1]["state"], "VALID_REPLAY")
        self.assertEqual(output[1]["best_bid"], "8")
        self.assertIsNone(output[1]["available_ts_ns"])

    async def test_raw_capture_stops_with_limit_and_keeps_ack_as_raw_frame(self):
        spec = {"id": "binance_spot_fixture", "url": "wss://example.invalid/ws",
                "topics": ["xautusdt@trade"], "venue": "binance"}
        with TemporaryDirectory() as temporary, patch("foundation.capture.connect", return_value=WebSocketFixture()):
            store = raw_store(temporary)
            result = await collect(spec, store, seconds=60, max_messages=2, instrument_key=KEY, code_revision="fixture")
            rows = list(store.iter_stream(result["run_id"], result["source_id"], result["connection_id"]))
        self.assertEqual(result["stop_reason"], "MESSAGE_CAP")
        self.assertEqual(result["received_frames"], 2)
        self.assertEqual([row[1]["channel"] for row in rows], ["ws_raw", "ws_raw", "boundary"])
        self.assertEqual(rows[0][2], b'{"result":null,"id":1}')


if __name__ == "__main__":
    unittest.main()
