import asyncio
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from decimal import Decimal
from hashlib import sha256
import json
import multiprocessing
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest
from unittest.mock import patch

import pyarrow as pa
import pyarrow.parquet as pq

from foundation.alignment import BookAsOf, closed_minutes
from foundation.archive import SourceError, daily_url, validate_archive
from foundation.capture import collect
from foundation.coverage import ArtifactEvidence, paired_instruments, verified_projection
from foundation.depth import derived_rows
from foundation.derivatives import SCHEMAS, instrument_row
from foundation.raw import QuotaExceeded, RawStore, Record
from foundation.replay import BoundedParquetBuffer, replay_books
from foundation.trades import TRADE_SCHEMA, trade_rows, unique_trade_rows

KEY = "bybit:perpetual:XAUTUSDT:" + "a" * 64
NOW = 1_796_640_000_000_000_000
BUDGET = 2**20


def store(path, *, name="synthetic", quota=BUDGET, quota_root=None):
    return RawStore(path, namespace=name, quota_bytes=quota, chunk_bytes=min(quota, 64 * 1024),
                    permission_status="authorized" if name == "real" else "fixture",
                    retention_policy="temporary", quota_root=quota_root)


def record():
    return Record("run", "source", "stream", "ws_raw", KEY, 0, NOW, b"{}", {}, {})


def interrupted_write(path, boundary):
    import foundation.raw as raw
    s = store(path)
    original_link, original_fsync = raw.os.link, raw.os.fsync

    def link(src, dst):
        if boundary == "staged":
            os._exit(41)
        original_link(src, dst)
        os._exit(41)

    def fsync(fd):
        if boundary == "before_sync":
            os._exit(41)
        original_fsync(fd)

    if boundary == "committed":
        s.append([record()], code_revision="test")
        os._exit(41)
    with patch("foundation.raw.os.link", side_effect=link), patch("foundation.raw.os.fsync", side_effect=fsync):
        s.append([record()], code_revision="test")


def book_frame(index, kind, bids=None, asks=None, *, time_ms=None, connection="book", seq=None):
    stamp = NOW + (index if time_ms is None else time_ms) * 10**6
    envelope = {"channel": "ws_raw" if kind != "boundary" else kind, "instrument_key": KEY,
                "run_id": "capture", "source_id": "bybit_linear_ws", "connection_id": connection,
                "ingest_seq": index, "local_receive_ts_ns": stamp,
                "provenance": {"subscription": ["orderbook.50.XAUTUSDT"]}}
    if kind == "boundary":
        return str(index), envelope, b"DISCONNECTED"
    data = {"topic": "orderbook.50.XAUTUSDT", "type": kind, "ts": stamp // 10**6,
            "cts": stamp // 10**6, "data": {"s": "XAUTUSDT", "u": index + 10,
            "seq": index + 100 if seq is None else seq, "b": bids or [], "a": asks or []}}
    return str(index), envelope, json.dumps(data)


def book_events(frames):
    return replay_books(frames, protocol="bybit", symbol="XAUTUSDT", instrument_key=KEY)


def eligible_rows(frames):
    rows = {}
    for table, row in derived_rows(book_events(frames), market_type="perpetual", stride=1):
        rows.setdefault(table, []).append(row)
    return rows


class BookRegression(unittest.TestCase):
    def test_final_bid_final_ask_and_both_removed_then_recovered(self):
        for bids, asks in (([["10", "0"]], []), ([], [["11", "0"]]), ([["10", "0"]], [["11", "0"]])):
            with self.subTest(bids=bids, asks=asks):
                updates = [book_frame(0, "snapshot", [["10", "1"]], [["11", "1"]]),
                           book_frame(1, "delta", bids, asks),
                           book_frame(2, "delta", [["10", "1"]], [["11", "1"]])]
                rows = eligible_rows(updates)
                self.assertEqual([r["raw_ref"] for r in rows["bbo"]], ["0", "2"])
                self.assertEqual(rows["book_checkpoints"][1]["state"], "VALID_REPLAY")
                self.assertIn("ineligible_bbo", [r["reason"] for r in rows["quality_intervals"]])
                self.assertIn("1", {r["raw_ref"] for r in rows["book_updates"]})
                self.assertFalse(any(row["ofi_eligible"] for row in rows["book_updates"]))
                self.assertTrue(all(not row["bbo_eligible"] for row in rows["book_updates"] if row["raw_ref"] == "1"))

    def test_one_sided_locked_crossed_and_reconnect(self):
        for ask in ([], [["10", "1"]], [["9", "1"]]):
            r = eligible_rows([
                book_frame(0, "snapshot", [["10", "1"]], ask),
                book_frame(1, "boundary"),
                book_frame(2, "delta", [], [["11", "1"]]),
                book_frame(3, "snapshot", [["10", "1"]], [["11", "1"]]),
            ])
            self.assertEqual([v["raw_ref"] for v in r["bbo"]], ["3"])
            self.assertNotEqual(r["book_checkpoints"][0]["stream_epoch"], r["book_checkpoints"][-1]["stream_epoch"])

    def test_quality_asof_does_not_bridge_empty_break_or_stale(self):
        frames = [
            book_frame(0, "snapshot", [["10", "1"]], [["11", "1"]]),
            book_frame(1, "delta", [["10", "2"]]),
            book_frame(2, "delta", [], [["11", "0"]]),
            book_frame(3, "delta", [], [["11", "1"]], time_ms=10),
            book_frame(4, "delta", [], [["11", "2"]], time_ms=950),
            book_frame(5, "delta", [], [["11", "3"]], time_ms=4000),
            book_frame(6, "boundary", time_ms=4010),
        ]
        emitted = eligible_rows(frames)["bbo"]
        by_ref = {r["raw_ref"]: r for r in emitted}
        rows = [{**row, **by_ref.get(row["raw_ref"], {})} for row, _, _ in book_events(frames)]
        view = BookAsOf(rows, instrument_key=KEY)
        self.assertIsNotNone(view.at(NOW + 1_000_000, require_delta=True))
        for ms in (0, 2, 4, 700, 1000, 4005):
            self.assertIsNone(view.at(NOW + ms * 10**6, require_delta=True), ms)

    def test_rest_bootstrap_closes_recovery_on_ws_bridge(self):
        key = "binance:perpetual:XAUTUSDT:" + "b" * 64
        def env(channel, conn, stamp):
            return {"run_id": "run", "source_id": "binance_usdm_public_ws", "channel": channel,
                    "connection_id": conn, "instrument_key": key, "ingest_seq": 0,
                    "local_receive_ts_ns": stamp, "provenance": {}}
        snap = ("s", env("snapshot", "rest", NOW + 100), json.dumps(
            {"lastUpdateId": 9, "bids": [["10", "1"]], "asks": [["11", "1"]]}))
        delta = ("d", env("delta", "ws", NOW), json.dumps(
            {"e": "depthUpdate", "s": "XAUTUSDT", "U": 9, "u": 10, "pu": 8, "b": [], "a": []}))
        rows = list(derived_rows(replay_books([delta], protocol="binance_usdm", symbol="XAUTUSDT",
                                             instrument_key=key, initial_snapshots=[snap]),
                                 market_type="perpetual", stride=1))
        recovering = next(row for table, row in rows if table == "quality_intervals" and row["state"] == "RECOVERING")
        quote = next(row for table, row in rows if table == "bbo")
        self.assertEqual((recovering["end_raw_ref"], recovering["end_input_ready_ts_ns"]), ("d", NOW + 100))
        self.assertEqual((quote["stream_epoch"], quote["input_ready_ts_ns"]), ("ws:0", NOW + 100))
        self.assertIsNone(quote["available_ts_ns"])
        self.assertTrue(all(r["level_observed_raw_ref"] == "s" for table, r in rows if table == "book_levels"))
        bad = (snap[0], {**snap[1], "run_id": "elsewhere"}, snap[2])
        with self.assertRaisesRegex(ValueError, "mix capture"):
            list(replay_books([delta], protocol="binance_usdm", symbol="XAUTUSDT",
                              instrument_key=key, initial_snapshots=[bad]))

    def test_versioned_replay_retains_bybit_cross_sequence_without_assuming_contiguous(self):
        steps = [book_frame(0, "snapshot", [["10", "1"]], [["11", "1"]]),
                 book_frame(4, "delta", [["10", "2"]], seq=110)]
        r = eligible_rows(steps)
        self.assertEqual([row["cross_sequence"] for row in r["book_updates"] if row["kind"] == "delta"], [110])

    def test_binance_rest_requires_request_binding_for_canonical_keys(self):
        kw = dict(protocol="binance_usdm", symbol="XAUTUSDT", raw_ref="fixture", receive_ns=NOW + 61*10**9,
                  instrument_key="binance:perpetual:XAUTUSDT:" + "a" * 64, safety_ns=700_000_000)
        body = [[NOW // 10**6, "1", "2", "1", "2", "3", NOW // 10**6 + 59999, "0", 1, "0", "0", "0"]]
        with self.assertRaisesRegex(ValueError, "bound"):
            list(closed_minutes(body, **kw))
        with self.assertRaisesRegex(ValueError, "request"):
            list(closed_minutes(body, request_url="https://fapi.binance.com/fapi/v1/klines?symbol=XAUUSDT&interval=1m", **kw))
        valid = "https://fapi.binance.com/fapi/v1/klines?symbol=XAUTUSDT&interval=1m"
        self.assertEqual(len(list(closed_minutes(body, request_url=valid, **kw))), 1)

    def test_dedup_merges_equal_native_ids_and_fails_on_conflict(self):
        row = {"instrument_key": KEY, "native_id_scope": "tested", "native_trade_id": "1", "aggregation": "aggregate",
               "event_ts_ns": 8, "price": Decimal(10), "quantity": Decimal(1), "native_quantity_unit": "XAUT",
               "taker_side": "BUY"}
        second = {**row, "connection_id": "new"}
        individual = {**row, "aggregation": "individual"}
        self.assertEqual(list(unique_trade_rows([row, second, individual], max_trades=3)), [row, individual])
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            list(unique_trade_rows([row, {**second, "quantity": Decimal(2)}], max_trades=3))


class StorageRegression(unittest.TestCase):
    def test_crash_boundaries_restore_or_quarantine(self):
        for boundary in ("before_sync", "staged", "published", "committed"):
            with self.subTest(boundary=boundary), TemporaryDirectory() as tmp:
                child = multiprocessing.get_context("spawn").Process(target=interrupted_write, args=(tmp, boundary))
                child.start()
                child.join(5)
                self.assertEqual(child.exitcode, 41)
                reopened = store(tmp)
                rows = list(reopened.iter_stream("run", "source", "stream"))
                self.assertEqual(len(rows), int(boundary == "committed"))
                if boundary != "committed":
                    reasons = {reason for _, reason in reopened.recovery}
                    self.assertIn("interrupted_staging", reasons)
                    self.assertEqual("uncommitted_raw" in reasons, boundary == "published")
                one = reopened.append([record()], code_revision="test")
                self.assertEqual(reopened.append([record()], code_revision="test"), one)
                self.assertEqual(len(list(reopened.iter_stream("run", "source", "stream"))), 1)

    def test_failed_insert_and_missing_or_corrupt_manifest_content(self):
        with TemporaryDirectory() as tmp:
            s = store(tmp)
            with s.connect() as db:
                db.execute("CREATE TRIGGER fail BEFORE INSERT ON chunks BEGIN SELECT RAISE(ABORT,'test'); END")
            with self.assertRaises(sqlite3.IntegrityError):
                s.append([record()], code_revision="test")
            s = store(tmp)
            self.assertEqual(s.recovery[0][1], "uncommitted_raw")
            with s.connect() as db:
                db.execute("DROP TRIGGER fail")
            h = s.append([record()], code_revision="test")
            (s.root / (h + ".jsonl.gz")).unlink()
            h2 = s.append([replace(record(), run_id="second")], code_revision="test")
            (s.root / (h2 + ".jsonl.gz")).write_bytes(b"damaged")
            s = store(tmp)
            self.assertEqual({reason for _, reason in s.recovery}, {"missing_raw", "checksum_mismatch"})
            with s.connect() as db:
                self.assertEqual(db.execute("SELECT count(*) FROM chunks").fetchone()[0], 0)
                self.assertEqual(db.execute("SELECT count(*) FROM quarantine").fetchone()[0], 2)
            self.assertEqual(len(list((s.root.parent / "quarantine").rglob("*.jsonl.gz"))), 2)

    def test_idempotent_normalized_publish_does_not_stage(self):
        with TemporaryDirectory() as tmp:
            s = store(tmp)
            p = s.root.parent / "normalized" / "output.parquet"
            p.parent.mkdir()
            s.publish_normalized(p, b"x" * 60000)
            s.quota_bytes = sum(p.stat().st_size for p in Path(tmp).rglob("*") if p.is_file())
            with patch("foundation.raw.NamedTemporaryFile") as staging:
                s.publish_normalized(p, b"x" * 60000)
            staging.assert_not_called()

    def test_shared_quota_serializes_concurrent_namespace_writes(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            left = store(root, quota=140_000)
            right = store(root/"second", quota=140_000, quota_root=root)
            start = Barrier(2)
            def publish(s):
                path = s.root.parent / "normalized" / "output"
                path.parent.mkdir()
                start.wait()
                try:
                    s.publish_normalized(path, b"a" * 75_000)
                except QuotaExceeded:
                    return False
                return True
            with ThreadPoolExecutor(2) as pool:
                outcomes = list(pool.map(publish, (left, right)))
            self.assertEqual(sum(outcomes), 1)
            self.assertLessEqual(sum(p.stat().st_size for p in root.rglob("*") if p.is_file()), 140_000)

    def test_journal_reserve_and_oversize_before_publication(self):
        with TemporaryDirectory() as tmp:
            s = store(tmp)
            used = s.database.stat().st_size
            s.quota_bytes = used + 5000
            with patch("foundation.raw.publish_file") as write:
                with self.assertRaisesRegex(QuotaExceeded, "quota"):
                    s.append([record()], code_revision="test")
            write.assert_not_called()
            with self.assertRaisesRegex(ValueError, "chunk limit"):
                s.append([replace(record(), payload=b"x" * 70_000)], code_revision="test")
            self.assertFalse(list(s.root.glob("*.jsonl.gz")))

    def test_archive_and_parquet_expansion_limits(self):
        import io
        import zipfile
        from datetime import date
        day = date(2026, 12, 1)
        _, filename = daily_url(day, "perpetual", "klines")
        packed = io.BytesIO()
        with zipfile.ZipFile(packed, "w", compression=zipfile.ZIP_DEFLATED) as zip_file:
            zip_file.writestr(filename + ".csv", "x" * 300_000)
        with self.assertRaisesRegex(SourceError, "UNCOMPRESSED_LIMIT"):
            validate_archive(packed.getvalue(), filename, day, "perpetual", "klines",
                             max_uncompressed=1000, max_rows=10)
        buffer = BoundedParquetBuffer(100)
        with self.assertRaises(QuotaExceeded):
            pq.write_table(pa.table({"x": range(100)}), buffer)
        self.assertLessEqual(len(buffer.getvalue()), 100)

    def test_quota_exhausted_capture_stops_instead_of_retrying_allocation(self):
        class Socket:
            async def __aenter__(self):
                return self
            async def __aexit__(self, *_):
                pass
            async def send(self, _):
                pass
            async def recv(self):
                return "{}"
        with TemporaryDirectory() as tmp:
            s = store(tmp)
            s.quota_bytes = s.database.stat().st_size + 100
            spec = {"id": "bybit_linear_ws", "venue": "bybit", "url": "wss://example.invalid",
                    "topics": ["orderbook.50.XAUTUSDT"]}
            with patch("foundation.capture.connect", return_value=Socket()):
                result = asyncio.run(collect(spec, s, instrument_key=KEY, code_revision="test", seconds=60, max_messages=2))
            self.assertEqual(result["stop_reason"], "QUOTA_EXHAUSTED")
            self.assertEqual(result["uncommitted_frames"], 1)
            self.assertFalse(result["boundary_persisted"])


class CoverageRegression(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.s = store(self.root, name="real")
        self.index = {}
        self.artifacts = []
        native = {"symbol": "XAUTUSDT", "baseCoin": "XAUT", "quoteCoin": "USDT", "settleCoin": "USDT"}
        body = {"retCode": 0, "result": {"category": "linear", "list": [native]}}
        e, ref = self.raw("bybit_instruments", "instrument_page", None, body)
        meta = instrument_row(native, ref, e, venue="bybit", market_type="perpetual")
        self.key = meta["instrument_key"]
        self.parquet("instruments", SCHEMAS["instruments"], [meta])
        tape = {"topic": "publicTrade.XAUTUSDT", "ts": NOW // 10**6,
                "data": [{"s": "XAUTUSDT", "T": NOW // 10**6, "i": "id", "p": "10", "v": "2", "S": "Buy"}]}
        e, ref = self.raw("bybit_linear_ws", "ws_raw", self.key, tape)
        self.trade, = trade_rows([(ref, e, json.dumps(tape))], protocol="bybit", symbol="XAUTUSDT",
                                 instrument_key=self.key, quantity_unit="XAUT", max_trades=2)

    def raw(self, source, channel, key, body):
        record = Record(source, source, "fixture", channel, key, 0, NOW, json.dumps(body).encode(), {}, {})
        h = self.s.append([record], code_revision="test")
        self.index[h] = {"path": str(self.s.root/f"{h}.jsonl.gz"), "envelopes": 1}
        return record.as_envelope(), h + ":0"

    def parquet(self, kind, schema, rows):
        p = self.s.root.parent / "normalized" / kind / "venue=bybit" / "market_type=perpetual" / "sample.parquet"
        p.parent.mkdir(parents=True, exist_ok=True)
        pq.write_table(pa.Table.from_pylist(rows, schema=schema), p)
        a = {"id": kind, "path": str(p), "sha256": sha256(p.read_bytes()).hexdigest(), "records": len(rows)}
        self.artifacts.append(a)
        return a

    def evidence(self, **extra):
        index = self.root/"index.json"
        index.write_text(json.dumps(self.index))
        return {
            "storage": {"root": str(self.root), "raw_index": {
                "path": str(index), "sha256": sha256(index.read_bytes()).hexdigest(), "records": len(self.index)}},
            "artifacts": self.artifacts,
            "coverage_observations": [{"capability": "signed_trades", "source": "bybit:perpetual:XAUTUSDT",
                                       "artifact_refs": ["trades"], "record_count": 1, "source_reachable": True,
                                       "real_sample_observed": True, "integrity_verified": True, **extra}],
        }

    def test_valid_typed_trade_then_unsupported_count_and_window(self):
        self.parquet("trades", TRADE_SCHEMA, [self.trade])
        verified = verified_projection(self.evidence())["coverage_observations"][0]
        self.assertTrue(verified["integrity_verified"])
        for extra in ({"record_count": 900}, {"windows": [{"scope": "fake"}]}):
            self.assertFalse(verified_projection(self.evidence(**extra))["coverage_observations"][0]["integrity_verified"])

    def test_unrelated_content_self_consistent_checksum_and_missing_file(self):
        artifact = self.parquet("trades", TRADE_SCHEMA, [self.trade])
        path = Path(artifact["path"])
        path.write_bytes(b"this is unrelated")
        artifact["sha256"] = sha256(path.read_bytes()).hexdigest()
        with self.assertRaises(ValueError):
            verified_projection(self.evidence())
        path.unlink()
        with self.assertRaises(FileNotFoundError):
            verified_projection(self.evidence())

    def test_wrong_instrument_missing_lineage_and_artifact_record_count(self):
        for update, pattern in (
            ({"instrument_key": self.key[:-1]+"q"}, "instrument"),
            ({"instrument_key": self.key[:-64]+"b"*64}, "lineage identity"),
            ({"raw_ref": "b"*64+":0"}, "Missing raw lineage"),
        ):
            with self.subTest(update=update):
                self.artifacts = self.artifacts[:1]
                self.parquet("trades", TRADE_SCHEMA, [{**self.trade, **update}])
                with self.assertRaisesRegex(ValueError, pattern):
                    verified_projection(self.evidence())
        self.artifacts = self.artifacts[:1]
        artifact = self.parquet("trades", TRADE_SCHEMA, [self.trade])
        artifact["records"] = 2
        with self.assertRaisesRegex(ValueError, "record count"):
            verified_projection(self.evidence())

    def test_correct_schema_but_forged_trade_value_does_not_count(self):
        self.parquet("trades", TRADE_SCHEMA, [{**self.trade, "quantity": Decimal(500)}])
        self.assertFalse(verified_projection(self.evidence())["coverage_observations"][0]["integrity_verified"])

    def test_single_leg_and_incompatible_cross_venue_terms(self):
        audit = ArtifactEvidence(self.evidence())
        other = "binance:perpetual:XAUTUSDT:"+"b"*64
        audit.metadata[other] = [dict(audit.metadata[self.key][0], venue="binance", settle="USDC")]
        self.assertFalse(paired_instruments(audit, self.key, [other]))
        audit.metadata[other][0]["settle"] = "USDT"
        self.assertTrue(paired_instruments(audit, self.key, [other]))
        self.assertFalse(paired_instruments(audit, self.key, []))
