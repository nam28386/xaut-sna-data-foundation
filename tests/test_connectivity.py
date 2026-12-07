"""Synthetic fixtures for the bounded connectivity probe."""

import hashlib
import json
import unittest
from unittest.mock import Mock, patch

from scripts import probe_connectivity as probe


RECEIVED = "2026-01-01T00:00:00+00:00"


def json_bytes(value):
    return json.dumps(value).encode()


class RestProbeTest(unittest.TestCase):
    def test_source_asset_is_exact_and_cursors_are_preserved(self):
        response = {"retCode": 0, "result": {"nextPageCursor": "opaque&token", "list": [
            {"symbol": "XAUUSDT", "baseCoin": "XAU"},
            {"symbol": "XAUTUSDT", "baseCoin": "XAUT", "status": "Trading", "private": "excluded"},
        ]}}
        summary, cursor, instruments = probe.page_summary(json_bytes(response), "bybit_instruments")
        self.assertEqual(summary["records"], 2)
        self.assertEqual(summary["xaut_instrument_count"], 1)
        self.assertEqual(instruments, [{"symbol": "XAUTUSDT", "baseCoin": "XAUT", "status": "Trading"}])
        self.assertEqual(cursor, "opaque&token")

    def test_empty_page_and_api_error_are_distinct(self):
        summary, _, _ = probe.page_summary(b'{"retCode":0,"result":{"list":[]}}', "bybit_instruments")
        self.assertEqual(summary["outcome"], "EMPTY")
        summary, _, _ = probe.page_summary(b'{"retCode":10006,"result":{}}', "bybit_instruments")
        self.assertEqual((summary["outcome"], summary["api_code"]), ("API_ERROR", 10006))

    def test_pagination_stops_on_repeated_cursor_and_redacts_cursor(self):
        spec = {"id": "sample", "method": "GET", "url": "https://api.bybit.com/test?category=linear",
                "kind": "bybit_instruments"}
        payload = b'{"result":{"list":[],"nextPageCursor":"opaque&token"}}'
        with patch.object(probe, "rest_request", return_value=(200, 200, 0, payload)) as request:
            row, _ = probe.inspect_rest(spec, {})
        self.assertEqual(request.call_count, 2)
        self.assertIn("cursor=opaque%26token", request.call_args.args[0])
        self.assertTrue(row["pagination_incomplete"])
        self.assertEqual(row["pages"][-1]["pagination"], "REPEATED_CURSOR")
        self.assertNotIn("opaque", json.dumps(row))

    def test_proxy_block_stops_subsequent_requests_to_same_host(self):
        spec = {"id": "initial", "method": "GET", "url": "https://api.bybit.com", "kind": "json"}
        blocks = {}
        with patch.object(probe, "rest_request", return_value=(None, 403, 56, b"")) as request:
            row, _ = probe.inspect_rest(spec, blocks)
            later, _ = probe.inspect_rest({**spec, "id": "later"}, blocks)
        self.assertEqual(row["outcome"], "PROXY_BLOCKED")
        self.assertEqual(later["blocked_by"], "initial")
        request.assert_called_once()

    def test_each_pagination_request_uses_the_run_budget(self):
        spec = {"id": "sample", "method": "GET", "url": "https://api.bybit.com/test",
                "kind": "bybit_instruments"}
        payload = b'{"result":{"list":[],"nextPageCursor":"next"}}'
        budget = probe.RestBudget({"max_requests": 1, "min_interval_s": 0})
        with patch.object(probe, "rest_request", return_value=(200, 200, 0, payload)) as request:
            row, _ = probe.inspect_rest(spec, {}, budget)
            later, _ = probe.inspect_rest(spec, {}, budget)
        self.assertTrue(row["pagination_incomplete"])
        self.assertEqual(row["pages"][0]["pagination"], "REQUEST_BUDGET")
        self.assertEqual(later["outcome"], "NOT_RUN_REQUEST_BUDGET")
        request.assert_called_once()

    def test_headers_and_json_without_market_records_are_not_gate_passes(self):
        spec = {"id": "archive", "method": "HEAD", "url": "https://data.binance.vision/a", "kind": "header"}
        with patch.object(probe, "rest_request", return_value=(200, 200, 0, b"headers")):
            row, _ = probe.inspect_rest(spec, {})
        self.assertEqual(row["outcome"], "HEADERS_ONLY")
        self.assertNotIn("sha256", row["pages"][0])
        summary, _, _ = probe.page_summary(b'{"foo":123}', "json")
        self.assertEqual(summary["outcome"], "RESPONSE_SHAPE_ONLY")


class WebSocketProbeTest(unittest.IsolatedAsyncioTestCase):
    async def test_blocked_host_never_connects(self):
        spec = {"id": "ws", "url": "wss://api.derive.xyz/v3/ws", "topics": ["sample"]}
        with patch.object(probe, "connect", new_callable=Mock) as connect:
            row = await probe.inspect_ws(spec, {"api.derive.xyz": "earlier"}, 60)
        self.assertEqual(row["outcome"], "SKIPPED_HOST_BLOCKED")
        connect.assert_not_called()

    async def test_ack_and_distinct_matching_shape_are_counted(self):
        row = {"acks": 0, "subscription_errors": 0, "messages": 0,
               "payloads": {"xautusdt@trade": 0}, "sample_fields": {}}
        digest = hashlib.sha256()
        for item in (
            {"result": None, "id": 1},
            {"e": "trade", "s": "XAUUSDT", "p": "1", "q": "2", "T": 1, "m": True},
            {"e": "trade", "s": "XAUTUSDT", "p": "1", "q": "2", "T": 1, "m": True},
        ):
            probe.summarize_message("binance", json_bytes(item), row, digest, RECEIVED)
        self.assertEqual(row["acks"], 1)
        self.assertEqual(row["messages"], 3)
        self.assertEqual(row["payloads"]["xautusdt@trade"], 1)
        self.assertNotEqual(digest.hexdigest(), hashlib.sha256().hexdigest())

    async def test_bybit_snapshot_and_delta_are_distinguished(self):
        topic = "orderbook.50.XAUTUSDT"
        row = {"acks": 0, "subscription_errors": 0, "messages": 0, "payloads": {topic: 0},
               "sample_fields": {}, "book_message_types": {"snapshot": 0, "delta": 0}}
        digest = hashlib.sha256()
        data = {"s": "XAUTUSDT", "b": [], "a": [], "u": 2, "seq": 99}
        for kind in ("snapshot", "delta"):
            message = json_bytes({"topic": topic, "type": kind, "data": data})
            probe.summarize_message("bybit", message, row, digest, RECEIVED)
        self.assertEqual(row["book_message_types"], {"snapshot": 1, "delta": 1})
        self.assertEqual(row["acks"], 0)
        self.assertEqual(row["payloads"][topic], 2)

    async def test_option_trade_topic_rejects_wrong_underlying(self):
        def option_trade(symbol):
            return {"data": [{"s": symbol, "T": 1, "p": "1", "v": "1"}]}
        self.assertFalse(probe.bybit_matches("publicTrade.XAUT", option_trade("XAU-7DEC26-4100-C")))
        self.assertTrue(probe.bybit_matches("publicTrade.XAUT", option_trade("XAUT-7DEC26-4100-C")))

    def test_bybit_option_command_response_accounts_for_partial_subscription(self):
        topics = ["publicTrade.XAUT", "tickers.XAUT-10DEC26-3525-C-USDT"]
        for accepted in (topics[:1], topics):
            with self.subTest(accepted=accepted):
                row = {"acks": 0, "subscription_errors": 0, "messages": 0, "payloads": dict.fromkeys(topics, 0)}
                response = {"type": "COMMAND_RESP", "success": True, "data": {
                    "successTopics": accepted, "failTopics": sorted(set(topics) - set(accepted)),
                }}
                probe.summarize_message("bybit", json_bytes(response), row, hashlib.sha256(), RECEIVED)
                self.assertEqual(row["ack_topics"], accepted)
                self.assertEqual(row["acks"], int(accepted == topics))
                self.assertEqual(row["subscription_errors"], int(accepted != topics))


if __name__ == "__main__":
    unittest.main()
