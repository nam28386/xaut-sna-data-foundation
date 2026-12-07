"""End-to-end engineering tests with synthetic public-feed equivalents."""

import asyncio
from datetime import date
from decimal import Decimal
from hashlib import sha256
import io
import json
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock, patch
import zipfile

import duckdb
import httpx

from foundation.archive import daily_url, fetch_daily
from foundation.capture import collect_sources
from foundation.depth import SCHEMAS as BOOK_SCHEMAS, write_depth
from foundation.derive import option_instrument, option_ticker
from foundation.derivatives import rows as derivatives
from foundation.discovery import discover, option_topics
from foundation.historical import normalize_daily, reconcile_bars
from foundation.raw import RawStore, Record
from foundation.replay import write_partitions
from scripts.report_coverage import is_accepted, overlap_windows


NOW = 1_767_225_600_000_000_000
OPTION = "XAUT-31DEC30-4000-C"
INSTRUMENT = "binance:spot:XAUTUSDT:synthetic-v1"


def store_at(root, quota=6_000_000):
    return RawStore(root, namespace="synthetic", quota_bytes=quota, chunk_bytes=100_000,
                    permission_status="synthetic_fixture", retention_policy="temporary")


def raw(seq, channel, data, *, key=INSTRUMENT, received=NOW, connection="stream"):
    return Record("fixture", "source", connection, channel, key, seq, received, json.dumps(data).encode(), {}, {})


def fixture_delta(first, final, bids=()):
    return {"e": "depthUpdate", "s": "XAUTUSDT", "U": first, "u": final, "b": list(bids), "a": []}


def input_stream(store):
    return store.iter_stream("fixture", "source", "stream")


class PublicSchemaRegression(unittest.TestCase):
    def test_coverage_requires_same_clock_scope_and_real_lineage(self):
        coverage = {
            ("binance:spot:XAUTUSDT", "event_utc"): {"bars": [(10, 20)], "trades": [(20, 30)]},
            ("bybit:spot:XAUTUSDT", "receive_utc"): {"trades": [(12, 18)]},
        }
        self.assertEqual(overlap_windows(["bars", "trades"], coverage), [])
        coverage["binance:spot:XAUTUSDT", "event_utc"]["trades"].append((17, 25))
        self.assertEqual([(w["start_ns"], w["end_ns"]) for w in overlap_windows(["bars", "trades"], coverage)],
                         [(17, 20)])
        observation = {"capability": "l2_delta", "real_sample_observed": True, "record_count": 2,
                       "raw_persisted": True, "schema_normalized": True, "integrity_verified": True,
                       "artifact_refs": ["book"]}
        self.assertFalse(is_accepted(observation, {"book": {}}))
        self.assertFalse(is_accepted({**observation, "replay_verified": True}, {}))

    def test_bybit_option_ws_quote_names_preserve_native_values(self):
        key = f"bybit:option:{OPTION}:fixture"
        message = {"topic": f"tickers.{OPTION}", "type": "snapshot", "ts": NOW // 1_000_000,
                   "data": {"symbol": OPTION, "bidPrice": "1", "askPrice": "2", "bidSize": "3",
                            "askSize": "4", "bidIv": "0.2", "askIv": "0.3", "markPriceIv": "0.25"}}
        record = raw(0, "ws_raw", message, key=key)
        entry, = derivatives([("ref", record.as_envelope(), record.payload)], table="option_chain",
                             protocol="bybit", symbol=OPTION, instrument_key=key)
        self.assertEqual((entry["bid_price"], entry["ask_size"], entry["mark_iv"]),
                         (Decimal(1), Decimal(4), Decimal("0.25")))
        self.assertEqual(entry["quality"], "QUOTE_AGE_UNKNOWN")

    def test_derive_expiry_seconds_and_ticker_milliseconds(self):
        native = {"instrument_name": "XAUT-20260101-4000-C", "base_currency": "XAUT",
                  "instrument_type": "option", "quote_currency": "USDC",
                  "option_details": {"strike": "4000", "expiry": NOW // 1_000_000_000,
                                     "option_type": "C", "index": "XAUT-USD"}}
        envelope = raw(0, "rest_json", {}).as_envelope()
        metadata = option_instrument(native, "meta", envelope)
        ticker = option_ticker({"t": NOW // 1_000_000, "a": "2", "b": "1"}, "ticker",
                               {**envelope, "instrument_key": metadata["instrument_key"]}, metadata)
        self.assertEqual((ticker["expiry_ts_ns"], ticker["publish_ts_ns"]), (NOW, NOW))
        self.assertEqual(ticker["quote_age_ns"], None)


class DepthIntegration(unittest.TestCase):
    def test_full_depth_zero_delete_and_gap_are_queryable_and_repeatable(self):
        snap = {"lastUpdateId": 8, "bids": [["8", "1"], ["7", "2"]], "asks": [["10", "1"], ["11", "2"]]}
        events = [
            raw(0, "snapshot", snap, received=NOW),
            raw(1, "delta", fixture_delta(9, 9, [["8", "0"], ["6", "3"]]), received=NOW + 1),
            raw(2, "delta", fixture_delta(11, 11), received=NOW + 2),
        ]
        with TemporaryDirectory() as root:
            storage = store_at(root)
            storage.append(events, code_revision="fixture")
            reports = [
                write_depth(input_stream(storage), (), storage, protocol="binance_spot", symbol="XAUTUSDT",
                            instrument_key=INSTRUMENT, market_type="spot", stride=1, max_rows=100)
                for _ in range(2)
            ]
            self.assertEqual(reports[0], reports[1])
            self.assertEqual(set(reports[0]), {"book_updates", "book_checkpoints", "book_levels", "bbo", "quality_intervals"})
            with duckdb.connect() as db:
                paths = {table: str(result[0][0]) for table, result in reports[0].items()}
                depth = db.execute("SELECT side, level, price FROM read_parquet(?) ORDER BY side, level",
                                   [paths["book_levels"]]).fetchall()
                zero = db.execute("SELECT count(*) FROM read_parquet(?) WHERE absolute_size = 0",
                                  [paths["book_updates"]]).fetchone()
                states = db.execute("SELECT state FROM read_parquet(?) ORDER BY receive_ts_ns",
                                    [paths["quality_intervals"]]).fetchall()
            self.assertEqual(depth, [("ask", 1, 10), ("ask", 2, 11), ("bid", 1, 7), ("bid", 2, 6)])
            self.assertEqual(zero, (1,))
            self.assertEqual(states, [("RECOVERING",), ("VALID_REPLAY",), ("INVALID",)])

    def test_multiple_calendar_partitions_and_namespace_budget(self):
        with TemporaryDirectory() as root:
            store = store_at(root)
            rows = [{"receive_ts_ns": NOW}, {"receive_ts_ns": NOW + 86_400_000_000_000}]
            target = store.root.parent / "normalized" / "checkpoint"
            paths = write_partitions(rows, BOOK_SCHEMAS["book_checkpoints"], target, venue="binance",
                                     market_type="spot", max_rows=2, max_bytes=store.quota_bytes, store=store)
            self.assertEqual([path.parent.name for path, _ in paths], ["date=2026-01-01", "date=2026-01-02"])
            with self.assertRaisesRegex(ValueError, "quota"):
                store.publish_normalized(target / "too-big", b"0" * store.quota_bytes)


class ArchiveIntegration(unittest.TestCase):
    def test_history_normalizes_and_reconciles_without_counting_aggregate_as_individual(self):
        day = date(2026, 1, 1)
        csv_by_kind = {
            "klines": "1767225600000000,9,10,8,9,2,1767225659999999,18,4,1,9,0\n",
            "aggTrades": "1,9,2,4,7,1767225600100000,true,true\n",
        }
        responses = {}
        for kind, csv_text in csv_by_kind.items():
            url, stem = daily_url(day, "spot", kind)
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as zipped:
                zipped.writestr(stem + ".csv", csv_text)
            responses[url] = buf.getvalue()
            responses[url + ".CHECKSUM"] = (sha256(responses[url]).hexdigest() + f"  {stem}.zip\n").encode()
        with TemporaryDirectory() as root, httpx.Client(transport=httpx.MockTransport(
            lambda request: httpx.Response(200, content=responses[str(request.url)])
        )) as client:
            store = store_at(root)
            paths = {}
            for kind in csv_by_kind:
                fetch_daily(client, store, day=day, market="spot", kind=kind, instrument_key=INSTRUMENT,
                            code_revision="fixture", max_download=10_000, max_uncompressed=10_000, max_rows=10)
                exports = normalize_daily(store, day=day, market="spot", kind=kind, instrument_key=INSTRUMENT,
                                          max_rows=10, quantity_unit="XAUT")
                paths[kind] = exports[0][0]
            with duckdb.connect() as db:
                times = db.execute("SELECT receive_ts_ns, available_ts_ns, csv_line FROM read_parquet(?)",
                                   [str(paths["klines"])]).fetchall()
            joined = reconcile_bars(paths["klines"], paths["aggTrades"], aggregation="aggregate")
            wrong_tape = reconcile_bars(paths["klines"], paths["aggTrades"], aggregation="individual")
        self.assertEqual(times, [(None, None, 1)])
        self.assertEqual(joined[0]["volume_delta"], 0)
        self.assertIsNone(joined[0]["count_delta"])
        self.assertEqual(wrong_tape, [])


class OptionsIntegration(unittest.TestCase):
    def test_public_pages_dynamic_topics_and_quality_use_observed_identity(self):
        item = {
            "symbol": OPTION, "baseCoin": "XAUT", "quoteCoin": "USDT", "settleCoin": "USDT",
            "optionsType": "Call", "deliveryTime": "1924905600000", "status": "Trading",
            "priceFilter": {"tickSize": "0.01"}, "lotSizeFilter": {"qtyStep": "0.001"},
        }
        requests = []

        def respond(request):
            requests.append(str(request.url))
            values = [dict(item, baseCoin="XAU")] if len(requests) == 1 else [item]
            cursor = "phase 2 & token" if len(requests) == 1 else ""
            return httpx.Response(200, json={
                "retCode": 0, "result": {"category": "option", "list": values, "nextPageCursor": cursor},
            })

        with TemporaryDirectory() as root, httpx.Client(transport=httpx.MockTransport(respond)) as client:
            store = store_at(root)
            with patch("foundation.discovery.sleep"), patch("foundation.discovery.time_ns", return_value=NOW):
                result = discover(client, store, category="option", code_revision="fixture")
            self.assertTrue(result["complete"])
            self.assertEqual(len(result["instruments"]), 1)
            self.assertIn("cursor=phase+2+%26+token", requests[-1])
            metadata = result["instruments"][0]
            key = metadata["instrument_key"]
            topics = option_topics(store, result["run_id"], key, now_ns=metadata["receive_ts_ns"] + 1)
            self.assertEqual(topics, [f"tickers.{OPTION}", f"orderbook.25.{OPTION}", "publicTrade.XAUT"])
            self.assertIsNone(metadata["contract_multiplier"])
            self.assertEqual(metadata["strike"], Decimal("4000"))
            with self.assertRaisesRegex(ValueError, "Repeat"):
                option_topics(store, result["run_id"], key, now_ns=metadata["receive_ts_ns"] + 901_000_000_000)
            ticker = {"topic": f"tickers.{OPTION}", "ts": NOW // 1_000_000, "data": {
                "symbol": OPTION, "timestamp": NOW // 1_000_000 - 30_000,
                "bid1Price": "5", "ask1Price": "6", "bid1Size": "1", "ask1Size": "1", "delta": "-0.1",
            }}
            missing = {**ticker, "data": {"symbol": OPTION}}
            empty = {**ticker, "data": {"symbol": OPTION, "bid1Price": "0", "ask1Price": "0"}}
            one_sided = {**ticker, "data": {"symbol": OPTION, "bid1Price": "0", "ask1Price": "5"}}
            quote_frames = [raw(i, "ws_raw", tick, key=key) for i, tick in enumerate((ticker, missing, empty, one_sided))]
            store.append(quote_frames, code_revision="fixture")
            rows = list(derivatives(input_stream(store), table="option_chain", protocol="bybit",
                                    symbol=OPTION, instrument_key=key, metadata=metadata))
            self.assertEqual([row["quality"] for row in rows], [
                "STALE_QUOTE", "MISSING_QUOTE", "EMPTY_QUOTE", "ONE_SIDED_QUOTE",
            ])
            self.assertEqual(rows[0]["delta"], Decimal("-0.1"))
            self.assertIsNone(rows[0]["available_ts_ns"])
            self.assertIsNone(rows[0]["open_interest"])

    def test_futures_liquidation_keeps_native_side_and_separate_clocks(self):
        mark = {"e": "markPriceUpdate", "s": "XAUTUSDT", "E": 13, "T": 44, "p": "12", "i": "11", "r": "-0.02"}
        order = {"e": "forceOrder", "E": 23, "o": {"s": "XAUTUSDT", "S": "SELL", "T": 19, "q": "1", "p": "9"}}
        with TemporaryDirectory() as root:
            store = store_at(root)
            store.append([raw(0, "ws_raw", mark), raw(1, "ws_raw", order)], code_revision="fixture")
            state = list(derivatives(input_stream(store), table="futures_state", protocol="binance_usdm",
                                     symbol="XAUTUSDT", instrument_key=INSTRUMENT))[0]
            liquidation = list(derivatives(input_stream(store), table="liquidations", protocol="binance_usdm",
                                           symbol="XAUTUSDT", instrument_key=INSTRUMENT))[0]
        self.assertEqual((state["mark_price"], state["index_price"]), (12, 11))
        self.assertEqual((state["publish_ts_ns"], state["next_funding_ns"]), (13_000_000, 44_000_000))
        self.assertIsNone(state["open_interest"])
        self.assertEqual((liquidation["native_side"], liquidation["event_ts_ns"]), ("SELL", 19_000_000))


class MultiStreamIntegration(unittest.IsolatedAsyncioTestCase):
    async def test_contended_manifest_does_not_cancel_other_streams(self):
        busy = sqlite3.OperationalError("database is locked")
        busy.sqlite_errorcode = sqlite3.SQLITE_BUSY
        spec = {"id": "fixture", "url": "wss://example.invalid/ws", "topics": ["orderbook.50.XAUTUSDT"]}
        finished = {"received_frames": 1, "stop_reason": "DEADLINE"}
        with TemporaryDirectory() as root, patch("foundation.capture.collect", side_effect=[busy, finished]):
            result = await collect_sources([(spec, INSTRUMENT), (spec, INSTRUMENT)], store_at(root),
                                           code_revision="fixture", seconds=60, max_messages=5, max_reconnects=0)
        self.assertEqual([item["stop_reason"] for item in result["streams"]], ["STORAGE_BUSY", "DEADLINE"])

    async def test_raw_gap_evidence_survives_automatic_resubscription(self):
        class Socket:
            def __init__(self, frames):
                self.frames = iter(frames)

            async def __aenter__(self):
                return self

            async def __aexit__(self, *_):
                pass

            async def send(self, message):
                self.request = json.loads(message)

            async def recv(self):
                return json.dumps(next(self.frames))

        def message(kind, seq):
            return {"topic": "orderbook.50.XAUTUSDT", "type": kind,
                    "data": {"s": "XAUTUSDT", "u": seq, "b": [["8", "1"]], "a": [["10", "1"]]}}

        spec = {"id": "fixture_bybit", "url": "wss://example.invalid/ws",
                "topics": ["orderbook.50.XAUTUSDT"], "venue": "bybit"}
        sockets = [Socket([message("snapshot", 10), message("delta", 9)]),
                   Socket([message("snapshot", 20), message("delta", 22)])]
        with TemporaryDirectory() as root, patch("foundation.capture.connect", side_effect=sockets), \
                patch("foundation.capture.asyncio.sleep", new_callable=AsyncMock):
            store = store_at(root)
            result = await collect_sources([(spec, INSTRUMENT)], store, code_revision="fixture",
                                           seconds=60, max_messages=4, max_reconnects=1)
            first, second = result["streams"][0]["sessions"]
            first_raw = list(store.iter_stream(first["run_id"], spec["id"], first["connection_id"]))
            self.assertEqual(first_raw[-1][2], b"CONTINUITY_FAILURE")
            self.assertEqual(json.loads(first_raw[-2][2])["data"]["u"], 9)
        self.assertEqual(first["book"]["reason"], "out_of_order")
        self.assertEqual(second["book"]["valid_updates"], 2)
        self.assertNotEqual(first["connection_id"], second["connection_id"])

    async def test_reconnect_retries_continuity_but_stops_on_network_block(self):
        first = {"received_frames": 2, "stop_reason": "CONTINUITY_FAILURE"}
        second = {"received_frames": 3, "stop_reason": "MESSAGE_CAP"}
        spec = {"id": "fixture", "url": "wss://example.invalid/ws", "topics": ["orderbook.50.XAUTUSDT"]}
        with TemporaryDirectory() as root, patch("foundation.capture.collect", AsyncMock(side_effect=[first, second])) as call, \
                patch("foundation.capture.asyncio.sleep", new_callable=AsyncMock):
            result = await collect_sources([(spec, INSTRUMENT)], store_at(root), code_revision="fixture",
                                           seconds=60, max_messages=5, max_reconnects=2)
            self.assertEqual(call.await_count, 2)
            self.assertEqual(call.call_args.kwargs["max_messages"], 3)
        self.assertEqual(result["streams"][0]["stop_reason"], "MESSAGE_CAP")
        with TemporaryDirectory() as root, patch("foundation.capture.collect", AsyncMock(return_value={
            "received_frames": 0, "stop_reason": "NETWORK_POLICY_BLOCKED",
        })) as call:
            result = await collect_sources([(spec, INSTRUMENT)], store_at(root), code_revision="fixture",
                                           seconds=60, max_messages=5, max_reconnects=3)
            self.assertEqual(call.await_count, 1)
        self.assertEqual(result["streams"][0]["stop_reason"], "NETWORK_POLICY_BLOCKED")
