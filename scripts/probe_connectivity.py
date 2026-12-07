"""Bounded public endpoint smoke checks. Persist summaries only."""

import argparse
import asyncio
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
from tempfile import NamedTemporaryFile
from time import monotonic, sleep
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import websockets
from websockets.asyncio.client import connect
from websockets.exceptions import InvalidProxyStatus, InvalidStatus, WebSocketException


ROOT = Path(__file__).resolve().parents[1]
BLOCK_CODES = {401, 403, 407, 418, 429, 451}
MAX_PAGES = 5
MAX_MESSAGES = 10_000


class RestBudget:
    def __init__(self, policy):
        self.remaining = policy["max_requests"]
        self.interval = policy["min_interval_s"]
        self.next_request = 0.0

    def take(self):
        if not self.remaining:
            return False
        delay = self.next_request - monotonic()
        if delay > 0:
            sleep(delay)
        self.next_request = monotonic() + self.interval
        self.remaining -= 1
        return True


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def rest_request(url, spec):
    command = [
        "curl", "--disable", "--silent", "--show-error", "--connect-timeout", "5",
        "--max-time", "10", "--max-filesize", "8000000", "--proto", "=https",
        "--write-out", "\n%{http_code} %{http_connect}",
    ]
    if spec["method"] == "HEAD":
        command.append("--head")
    result = subprocess.run([*command, url], capture_output=True, check=False)
    if not result.stdout:
        return None, None, result.returncode, b""
    body, _, codes = result.stdout.rpartition(b"\n")
    status, proxy = map(int, codes.split())
    return status or None, proxy or None, result.returncode, body


def page_summary(raw, kind):
    try:
        obj = json.loads(raw)
    except (ValueError, UnicodeError):
        return {"outcome": "NON_JSON"}, None, []
    top_fields = sorted(obj) if isinstance(obj, dict) else []
    result = obj.get("result", obj) if isinstance(obj, dict) else obj
    if isinstance(obj, dict):
        api_code = obj.get("retCode", obj.get("code", 0))
        if api_code != 0 or obj.get("error") is not None:
            public_code = api_code if isinstance(api_code, int) else None
            return {"outcome": "API_ERROR", "api_code": public_code, "fields": top_fields}, None, []
    cursor = None
    instruments = []
    if kind == "binance_instruments":
        rows = result.get("symbols") if isinstance(result, dict) else None
        fields = ("symbol", "baseAsset", "status", "contractType", "deliveryDate")
        if isinstance(rows, list):
            instruments = [
                {key: item[key] for key in fields if key in item}
                for item in rows if isinstance(item, dict)
                and item.get("baseAsset") == "XAUT" and isinstance(item.get("symbol"), str)
            ]
    elif kind == "bybit_instruments":
        rows = result.get("list") if isinstance(result, dict) else None
        cursor = result.get("nextPageCursor") if isinstance(result, dict) else None
        fields = ("symbol", "baseCoin", "status", "contractType", "deliveryTime", "optionsType")
        if isinstance(rows, list):
            instruments = [
                {key: item[key] for key in fields if key in item}
                for item in rows if isinstance(item, dict)
                and item.get("baseCoin") == "XAUT" and isinstance(item.get("symbol"), str)
            ]
    else:
        rows = result.get("list", result.get("instruments")) if isinstance(result, dict) else result
    row = {"fields": top_fields[:40], "outcome": "RESPONSE_SHAPE_ONLY"}
    if isinstance(result, dict):
        row["result_fields"] = sorted(result)[:40]
    if isinstance(rows, list):
        row["records"] = len(rows)
        first = next((item for item in rows if isinstance(item, dict)), {})
        row["record_fields"] = sorted(first)[:40]
        if not rows:
            row["outcome"] = "EMPTY"
    elif kind.endswith("_instruments"):
        row["outcome"] = "UNEXPECTED_SHAPE"
    if kind in {"binance_instruments", "bybit_instruments"}:
        row["xaut_instrument_count"] = len(instruments)
        row["identity_examples"] = instruments[:3]
        if rows and not instruments:
            row["outcome"] = "NO_EXACT_XAUT_ON_PAGE"
    return row, cursor if isinstance(cursor, str) and cursor else None, instruments


def inspect_rest(spec, blocks, budget=None):
    url = spec["url"]
    host = urlsplit(url).hostname
    row = {"id": spec["id"], "method": spec["method"], "url": url, "started_utc": timestamp()}
    if host in blocks:
        return {**row, "outcome": "SKIPPED_HOST_BLOCKED", "blocked_by": blocks[host]}, []
    pages = []
    instruments = []
    cursors = set()
    request_url = url
    for _ in range(MAX_PAGES):
        if budget is not None and not budget.take():
            if not pages:
                return {**row, "outcome": "NOT_RUN_REQUEST_BUDGET"}, []
            pages[-1]["pagination"] = "REQUEST_BUDGET"
            break
        status, proxy, exit_code, raw = rest_request(request_url, spec)
        page = {"http_status": status, "proxy_connect_status": proxy, "curl_exit": exit_code}
        pages.append(page)
        if proxy in BLOCK_CODES or status in BLOCK_CODES:
            blocks[host] = spec["id"]
            page["outcome"] = "PROXY_BLOCKED" if proxy in BLOCK_CODES else "ORIGIN_BLOCKED"
            break
        if exit_code or status != 200:
            page["outcome"] = "HTTP_ERROR" if status and status != 200 else "TRANSPORT_ERROR"
            break
        if spec["kind"] == "header":
            page["outcome"] = "HEADERS_ONLY"
            break
        page["bytes"] = len(raw)
        page["sha256"] = hashlib.sha256(raw).hexdigest()
        shape, cursor, found = page_summary(raw, spec["kind"])
        page.update(shape)
        if page.get("api_code") in {10006, 10009, -1003}:
            blocks[host] = spec["id"]
            page["outcome"] = "ORIGIN_API_BLOCKED"
            break
        instruments.extend(found)
        page["has_next_page"] = bool(cursor)
        if not cursor:
            break
        if cursor in cursors:
            page["pagination"] = "REPEATED_CURSOR"
            break
        cursors.add(cursor)
        parts = urlsplit(url)
        query = [*parse_qsl(parts.query), ("cursor", cursor)]
        request_url = urlunsplit(parts._replace(query=urlencode(query)))
    row["pages"] = pages
    row["outcome"] = pages[-1]["outcome"]
    if pages[-1].get("has_next_page"):
        row["pagination_incomplete"] = True
    return row, instruments


def bybit_matches(topic, payload):
    channel, symbol = topic.split(".", 1)
    if channel == "orderbook":
        symbol = symbol.split(".", 1)[1]
    data = payload.get("data")
    if channel == "publicTrade":
        return isinstance(data, list) and any(
            isinstance(item, dict) and isinstance(item.get("s"), str)
            and (item["s"] == symbol or (symbol == "XAUT" and item["s"].startswith("XAUT-")))
            and {"T", "p", "v"} <= item.keys() for item in data
        )
    if channel == "allLiquidation":
        return isinstance(data, list) and any(
            isinstance(item, dict) and item.get("s") == symbol and {"T", "S", "v", "p"} <= item.keys()
            for item in data
        )
    if not isinstance(data, dict):
        return False
    if channel == "orderbook":
        return data.get("s") == symbol and {"b", "a", "u", "seq"} <= data.keys()
    return channel == "tickers" and data.get("symbol") == symbol and bool(data.keys() - {"symbol"})


def binance_topic(payload):
    event = payload.get("e")
    if event == "forceOrder":
        order = payload.get("o")
        return "forceOrder" if isinstance(order, dict) and order.get("s") == "XAUTUSDT" else None
    if payload.get("s") != "XAUTUSDT":
        return None
    if event == "depthUpdate" and {"U", "u", "b", "a"} <= payload.keys():
        return "depth@100ms"
    if event in {"trade", "aggTrade"} and {"p", "q", "T", "m"} <= payload.keys():
        return event
    if event == "markPriceUpdate" and {"p", "i", "r", "T"} <= payload.keys():
        return "markPrice@1s"
    if {"u", "b", "B", "a", "A"} <= payload.keys():
        return "bookTicker"
    return None


def summarize_message(venue, raw, row, digest, received):
    row["messages"] += 1
    payload = json.loads(raw)
    if not isinstance(payload, dict):
        return
    if venue == "binance":
        if payload.get("id") == 1 and "result" in payload and payload["result"] is None:
            row["acks"] += 1
            return
        if payload.get("id") == 1 and ("code" in payload or "error" in payload):
            row["subscription_errors"] += 1
            return
        channel = binance_topic(payload)
        topic = "xautusdt@" + channel if channel else None
    else:
        if payload.get("op") == "subscribe":
            field = "acks" if payload.get("success") is True else "subscription_errors"
            row[field] += 1
            return
        if payload.get("type") == "COMMAND_RESP":
            data = payload.get("data")
            if isinstance(data, dict) and isinstance(data.get("successTopics"), list):
                accepted = {topic for topic in data["successTopics"] if isinstance(topic, str)}
                requested = row["payloads"].keys()
                row["ack_topics"] = sorted(requested & accepted)
                field = "acks" if payload.get("success") is True and requested <= accepted else "subscription_errors"
                row[field] += 1
            return
        topic = payload.get("topic")
        if not isinstance(topic, str) or not bybit_matches(topic, payload):
            return
    if topic not in row["payloads"]:
        return
    row["payloads"][topic] += 1
    clock_summary = row.setdefault("receive_clock_utc", {}).setdefault(topic, {})
    clock_summary.setdefault("first", received)
    clock_summary["last"] = received
    if payload.get("type") in {"snapshot", "delta"}:
        row["book_message_types"][payload["type"]] += int(topic.startswith("orderbook."))
    row["sample_fields"].setdefault(topic, sorted(payload))
    encoded = raw.encode() if isinstance(raw, str) else raw
    digest.update(len(encoded).to_bytes(8, "big"))
    digest.update(encoded)


async def bybit_heartbeat(ws):
    while True:
        await asyncio.sleep(20)
        await ws.send('{"op":"ping"}')


async def inspect_ws(spec, blocks, seconds):
    url = spec["url"]
    host = urlsplit(url).hostname
    row = {"id": spec["id"], "url": url, "started_utc": timestamp(), "topics": spec["topics"]}
    if host in blocks:
        return {**row, "outcome": "SKIPPED_HOST_BLOCKED", "blocked_by": blocks[host]}
    row.update(
        acks=0, messages=0, subscription_errors=0, payloads=dict.fromkeys(spec["topics"], 0),
        book_message_types={"snapshot": 0, "delta": 0}, sample_fields={}, malformed_messages=0,
    )
    digest = hashlib.sha256()
    loop = asyncio.get_running_loop()
    try:
        # Bybit Options answers application pings but may leave protocol pings unanswered.
        ping_interval = None if spec["id"] == "bybit_option_ws" else 20
        async with connect(url, open_timeout=8, close_timeout=2, max_size=1_048_576, max_queue=16,
                           ping_interval=ping_interval) as ws:
            request = (
                {"method": "SUBSCRIBE", "params": spec["topics"], "id": 1} if spec["venue"] == "binance"
                else {"op": "subscribe", "args": spec["topics"]}
            )
            started = loop.time()
            heartbeat = None
            try:
                async with asyncio.timeout(seconds):
                    await ws.send(json.dumps(request))
                    if spec["venue"] == "bybit":
                        heartbeat = asyncio.create_task(bybit_heartbeat(ws))
                    while row["messages"] < MAX_MESSAGES:
                        raw = await ws.recv()
                        received = timestamp()
                        try:
                            summarize_message(spec["venue"], raw, row, digest, received)
                        except (ValueError, UnicodeError):
                            row["malformed_messages"] += 1
            except TimeoutError:
                row["stop"] = "DEADLINE"
            else:
                row["stop"] = "MESSAGE_CAP"
            finally:
                if heartbeat is not None:
                    heartbeat.cancel()
                    await asyncio.gather(heartbeat, return_exceptions=True)
                row["observation_seconds"] = round(loop.time() - started, 3)
        row["outcome"] = (
            "ACK_AND_SHAPED_PAYLOAD" if row["acks"] and any(row["payloads"].values())
            else "INCOMPLETE_STREAM"
        )
    except (InvalidProxyStatus, InvalidStatus) as exc:
        proxy = isinstance(exc, InvalidProxyStatus)
        code = exc.response.status_code
        row["proxy_connect_status" if proxy else "http_status"] = code
        row["outcome"] = "PROXY_REJECTED" if proxy else "ORIGIN_REJECTED"
        if code in BLOCK_CODES:
            blocks[host] = spec["id"]
    except (OSError, TimeoutError, WebSocketException) as exc:
        row["outcome"] = type(exc).__name__
    if any(row["payloads"].values()):
        row["selected_messages_sha256"] = digest.hexdigest()
    return row


async def run(args):
    config = json.loads((ROOT / "configs/connectivity.json").read_text())
    source = json.loads((ROOT / "configs/sources.json").read_text())
    budget = RestBudget(source["probe_policy"])
    blocks = {}
    for path in args.blocked_evidence:
        for row in json.loads(path.read_text()):
            if row.get("status_connect", row.get("proxy_status")) in BLOCK_CODES:
                blocks[urlsplit(row["url"]).hostname] = f"{path.name}:{row['id']}"
    rest = []
    option_symbols = []
    if not args.supplemental:
        probes = []
        for entry in source["rest_probes"]:
            kind = "json"
            if entry["kind"] == "binance_symbols":
                kind = "binance_instruments"
            elif entry["id"] in {"bybit_spot_meta", "bybit_linear_meta", "bybit_option_meta"}:
                kind = "bybit_instruments"
            probes.append({**entry, "method": "GET", "kind": kind})
    else:
        probes = config["rest"]
    if args.rest_id:
        invalid = set(args.rest_id) - {spec["id"] for spec in probes}
        if invalid:
            raise SystemExit(f"ID REST không có trong nhóm đã chọn: {sorted(invalid)}")
        probes = [spec for spec in probes if spec["id"] in args.rest_id]
    for spec in probes:
        row, instruments = inspect_rest(spec, blocks, budget)
        rest.append(row)
        if spec["id"] in {"bybit_option_meta", "bybit_option_instruments"}:
            option_symbols = sorted({
                item["symbol"] for item in instruments if item.get("status") == "Trading"
                and item["symbol"].startswith("XAUT-")
            })
    websocket = []
    for spec in [] if args.rest_only else config["websocket"]:
        if spec["id"] == "bybit_option_ws" and option_symbols:
            symbol = option_symbols[0]
            spec["topics"].extend([f"tickers.{symbol}", f"orderbook.25.{symbol}"])
        websocket.append(await inspect_ws(spec, blocks, args.seconds))
    return {
        "schema_version": 1,
        "finished_utc": timestamp(),
        "python": platform.python_version(),
        "websockets": websockets.__version__,
        "revision": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "observation_seconds_per_ws": args.seconds,
        "rest_requests_attempted": source["probe_policy"]["max_requests"] - budget.remaining,
        "rest": rest,
        "websocket": websocket,
        "bybit_selected_option": option_symbols[0] if option_symbols else None,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, choices=range(60, 121), default=60)
    parser.add_argument("--blocked-evidence", type=Path, action="append", default=[])
    parser.add_argument("--supplemental", action="store_true")
    parser.add_argument("--rest-id", action="append", default=[])
    parser.add_argument("--rest-only", action="store_true")
    args = parser.parse_args()
    summary = asyncio.run(run(args))
    directory = ROOT / "evidence-local"
    directory.mkdir(exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", prefix="connectivity-", suffix=".json",
                            dir=directory, delete=False) as file:
        json.dump(summary, file, indent=2)
        file.write("\n")
        file.flush()
        os.fsync(file.fileno())
    print(Path(file.name).relative_to(ROOT))


if __name__ == "__main__":
    main()
