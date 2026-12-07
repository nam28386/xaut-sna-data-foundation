import json
import unittest
from decimal import Decimal as D
from tempfile import TemporaryDirectory
from unittest.mock import patch

from foundation.alignment import BackwardAsOf, closed_minutes, publication_fresh_at
from foundation.capture import collect
from foundation.derivatives import match_observed_option_book, quote_observations
from foundation.raw import RawStore
from foundation.reconciliation import execution_minute_audit
from foundation.replay import replay_books
from scripts.report_coverage import snapshot


class FinalAcceptance(unittest.TestCase):
    def test_constituent_execution_after_boundary_explains_aggregate_difference(self):
        bars = [{"open_time": 0, "close_time": 59_999, "volume": "1", "count": 1},
                {"open_time": 60_000, "close_time": 119_999, "volume": "0.401", "count": 1}]
        aggregates = [{"agg_trade_id": 7, "first_trade_id": 10, "last_trade_id": 11, "transact_time": 59_948,
                       "quantity": "1.401", "price": "4000", "is_buyer_maker": "false"}]
        executions = [{"id": 10, "qty": "1", "time": 59_948, "price": "4000", "is_buyer_maker": "false"},
                      {"id": 11, "qty": "0.401", "time": 60_035, "price": "4000", "is_buyer_maker": "false"}]
        audit = execution_minute_audit(bars, aggregates, executions)
        self.assertEqual([x["status"] for x in audit["aggregate_discrepancies"]], ["EXPLAINED", "EXPLAINED"])
        self.assertEqual([x["timing_explanation"] for x in audit["aggregate_discrepancies"]], ["-0.401", "0.401"])
        executions[1]["price"] = "4001"
        audit = execution_minute_audit(bars, aggregates, executions)
        self.assertEqual({x["status"] for x in audit["aggregate_discrepancies"]}, {"QUARANTINED"})

    def test_duplicate_execution_is_rejected(self):
        row = {"id": 10, "qty": "1", "time": 0, "price": "4000", "is_buyer_maker": "false"}
        with self.assertRaisesRegex(ValueError, "Duplicate native execution"):
            execution_minute_audit([], [], [row, row])

    def test_snapshot_can_precede_delta_in_replay_but_not_in_observation_time(self):
        def event(kind, timestamp, body):
            return (kind, {"channel": kind, "instrument_key": "x", "connection_id": kind,
                           "ingest_seq": 0, "local_receive_ts_ns": timestamp, "provenance": {}}, json.dumps(body))
        snapshot = event("snapshot", 150, {"lastUpdateId": 10, "bids": [["1", "1"]], "asks": [["2", "1"]]})
        delta = event("delta", 100, {"s": "XAUTUSDT", "e": "depthUpdate", "U": 10, "u": 11, "pu": 9,
                                     "b": [["1", "2"]], "a": []})
        rows = [r for r, _, _ in replay_books([delta], protocol="binance_usdm", symbol="XAUTUSDT",
                                               instrument_key="x", initial_snapshots=[snapshot])]
        self.assertEqual([r["receive_ts_ns"] for r in rows], [150, 100])
        self.assertEqual([r["input_ready_ts_ns"] for r in rows], [150, 150])
        self.assertEqual(rows[1]["state"], "VALID_REPLAY")
        self.assertIsNone(rows[1]["available_ts_ns"])

    def test_book_recency_does_not_fill_native_quote_age(self):
        quote = {"instrument_key": "x", "receive_ts_ns": 100, "bid_price": D(1), "ask_price": D(2),
                 "bid_size": D(3), "ask_size": D(4)}
        quote.update(quote_observations(quote, native_quote=None, published=90, received=100))
        book = {"instrument_key": "x", "input_ready_ts_ns": 95, "best_bid": D(1), "best_ask": D(2),
                "bid_size": D(3), "ask_size": D(4), "event_ts_ns": 85, "raw_ref": "book"}
        matched = match_observed_option_book(quote, book, max_recency_ns=20)
        self.assertEqual((matched["observed_book_recency_ns"], matched["matching_engine_book_ts_ns"]), (5, 85))
        self.assertEqual(matched["transport_lag_ns"], 10)
        self.assertIsNone(matched["quote_age_ns"])
        self.assertIsNone(match_observed_option_book(quote, {**book, "input_ready_ts_ns": 101},
                                                     max_recency_ns=20)["book_raw_ref"])

    def test_closed_candle_and_asof_exclude_unfinished_future_and_wrong_scope(self):
        native = [[0, "1", "2", "1", "2", "3", 59_999, "0", 2, "0", "0", "0"]]
        kwargs = dict(protocol="binance_usdm", symbol="XAUTUSDT", raw_ref="bar", instrument_key="x", safety_ns=10)
        self.assertEqual(list(closed_minutes(native, receive_ns=60_000_000_005, **kwargs)), [])
        row, = closed_minutes(native, receive_ns=60_000_000_010, **kwargs)
        lookup = BackwardAsOf([row], clock="receive_ts_ns", instrument_key="x")
        self.assertIsNone(lookup.at(60_000_000_009, max_age_ns=100))
        self.assertIsNone(lookup.at(60_000_000_111, max_age_ns=100))
        with self.assertRaisesRegex(ValueError, "different instrument"):
            BackwardAsOf([row], clock="receive_ts_ns", instrument_key="y")

    def test_coverage_admits_only_declared_quality_checked_anchors(self):
        sources = {"capabilities": ["trades", "bbo"], "rest_probes": [], "stream_plans": [], "archive_plans": []}
        families = {"families": [{"id": "fixture", "required_capabilities": ["trades", "bbo"],
                                  "optional_capabilities": [], "interpretation_limit": "fixture", "caveat": ""}]}
        window = {"scope": "same", "clock": "local_receive_utc_ns", "start_ns": 10, "end_ns": 25,
                  "instrument_keys": ["x"], "quality_verified": True}
        observed = {"artifact_refs": ["fixture"], "record_count": 2, "real_sample_observed": True,
                    "raw_persisted": True, "schema_normalized": True, "integrity_verified": True,
                    "replay_verified": True}
        evidence = {"run_id": "fixture", "finished_utc": "fixture",
                    "artifacts": [{"id": "fixture", "path": "/tmp/fixture", "sha256": "a" * 64, "records": 2}],
                    "coverage_scopes": {"same": {"clock": "local_receive_utc_ns", "instrument_keys": ["x"],
                                                 "mode": "sampled_anchor", "anchor_timestamps_ns": [10, 20]}},
                    "coverage_observations": [
                        {**observed, "capability": "bbo", "windows": [window]},
                        {**observed, "capability": "trades", "windows": [{**window, "start_ns": 19, "end_ns": 22}]},
                    ]}
        result = snapshot(sources, families, evidence)
        self.assertEqual(result["families"][0]["point_in_time_anchors"], 1)
        self.assertEqual(result["families"][0]["observation_windows"][0]["start_ns"], 20)
        window["instrument_keys"] = ["wrong"]
        with self.assertRaisesRegex(ValueError, "instrument or quality scope"):
            snapshot(sources, families, evidence)

    def test_local_recency_cannot_admit_backlogged_publication(self):
        limits = {"max_lag_ns": 150, "clock_uncertainty_ns": 70}
        self.assertFalse(publication_fresh_at(10, 1000, 1001, **limits))
        self.assertFalse(publication_fresh_at(1080, 1000, 1001, **limits))
        self.assertFalse(publication_fresh_at(None, 1000, 1001, **limits))
        self.assertTrue(publication_fresh_at(900, 1000, 1001, **limits))


class CaptureBatchRegression(unittest.IsolatedAsyncioTestCase):
    async def test_batched_book_frames_and_terminal_boundary_are_durable_in_order(self):
        class Socket:
            async def __aenter__(self):
                self.sequence = 9
                return self

            async def __aexit__(self, *_):
                pass

            async def send(self, _):
                pass

            async def recv(self):
                self.sequence += 1
                return json.dumps({"topic": "orderbook.50.XAUTUSDT",
                                   "type": "snapshot" if self.sequence == 10 else "delta",
                                   "data": {"s": "XAUTUSDT", "u": self.sequence, "b": [["1", "1"]],
                                            "a": [["2", "1"]]}})

        spec = {"id": "fixture", "venue": "bybit", "url": "wss://example.invalid",
                "topics": ["orderbook.50.XAUTUSDT"]}
        with TemporaryDirectory() as path:
            store = RawStore(path, namespace="synthetic", quota_bytes=2**20, chunk_bytes=2**16,
                             permission_status="synthetic_fixture", retention_policy="temporary")
            with patch("foundation.capture.connect", return_value=Socket()):
                result = await collect(spec, store, instrument_key="fixture", code_revision="fixture",
                                       seconds=60, max_messages=9)
            retained = list(store.iter_stream(result["run_id"], "fixture", result["connection_id"]))
        self.assertEqual([row[1]["ingest_seq"] for row in retained], list(range(10)))
        self.assertEqual(retained[-1][2], b"MESSAGE_CAP")
        self.assertEqual(result["book"]["valid_updates"], 9)
        self.assertLess(len(result["chunks"]), 9)
