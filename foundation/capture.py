"""Bounded raw capture for one configured public WebSocket connection."""

import asyncio
import json
import sqlite3
from time import monotonic, time_ns
from urllib.parse import urlsplit
from uuid import uuid4

import httpx
from websockets.asyncio.client import connect
from websockets.exceptions import InvalidProxyStatus, InvalidStatus, WebSocketException

from .archive import SourceError
from .book import OrderBook
from .raw import QuotaExceeded, Record, canonical_json
from .replay import book_message


DEPTH_BATCH_SIZE = 24
DEPTH_BATCH_WAIT = 0.12


class Batch:
    def __init__(self, store, code_revision):
        self.store = store
        self.code_revision = code_revision
        self.records = []
        self.size = 0
        self.chunks = []

    def append(self, record):
        size = len(canonical_json(record.as_envelope())) + 1
        if size > self.store.chunk_bytes:
            raise ValueError("Message exceeds the raw chunk limit")
        if self.size + size > self.store.chunk_bytes or len(self.records) == 100:
            self.flush()
        self.records.append(record)
        self.size += size

    def flush(self):
        if self.records:
            try:
                chunk = self.store.append(self.records, code_revision=self.code_revision)
            except OSError as exc:
                raise ValueError("Raw store write failed") from exc
            self.chunks.append(chunk)
        self.records.clear()
        self.size = 0


class DepthMonitor:
    def __init__(self, protocol, symbol, *, wait_for_snapshot, expected_topic=None):
        self.book = OrderBook(protocol, symbol)
        self.wait_for_snapshot = wait_for_snapshot
        self.buffer = []
        self.expected_topic = expected_topic
        self.reason = None
        self.valid_updates = 0
        self.first_valid_ns = None
        self.last_valid_ns = None

    def bootstrap(self, payload, received):
        kind, message = book_message(self.book.protocol, "snapshot", payload)
        self.apply(kind, message, received)
        self.wait_for_snapshot = False
        for kind, message, instant in self.buffer:
            if not self.reason:
                self.apply(kind, message, instant)
        self.buffer.clear()

    def observe(self, payload, received):
        kind, message = book_message(self.book.protocol, "ws_raw", payload, expected_topic=self.expected_topic)
        if kind is None:
            return
        if self.wait_for_snapshot:
            if len(self.buffer) == 32:
                self.reason = "SNAPSHOT_BUFFER_LIMIT"
                return
            self.buffer.append((kind, message, received))
        else:
            self.apply(kind, message, received)

    def apply(self, kind, message, received):
        event = self.book.apply(message, kind=kind)
        if event.state == "INVALID":
            self.reason = event.reason
        elif event.state == "VALID_REPLAY":
            self.valid_updates += 1
            self.last_valid_ns = received
            if self.first_valid_ns is None:
                self.first_valid_ns = received


def monitor_for(spec):
    if len(spec["topics"]) != 1:
        return None
    topic = spec["topics"][0]
    if spec["venue"] == "bybit" and topic.startswith("orderbook."):
        return DepthMonitor("bybit", topic.rsplit(".", 1)[1], wait_for_snapshot=False, expected_topic=topic)
    if spec["id"] in {"binance_spot_ws", "binance_usdm_public_ws"} and "@depth@" in topic:
        protocol = "binance_spot" if spec["id"] == "binance_spot_ws" else "binance_usdm"
        return DepthMonitor(protocol, "XAUTUSDT", wait_for_snapshot=True)
    return None


def finish_snapshot(task, store, run_id, source_id, monitor):
    try:
        result = task.result()
    except SourceError as exc:
        return None, exc.state
    rows = list(store.iter_stream(run_id, source_id, result["connection_id"]))
    if len(rows) != 1:
        raise ValueError("Expected exactly one persisted snapshot")
    _, envelope, payload = rows[0]
    monitor.bootstrap(payload, envelope["local_receive_ts_ns"])
    return result, None


async def heartbeat(ws):
    while True:
        await asyncio.sleep(20)
        await ws.send('{"op":"ping"}')


async def fetch_binance_snapshot(spec, store, run_id, instrument_key, code_revision):
    urls = {
        "binance_spot_ws": "https://data-api.binance.vision/api/v3/depth?symbol=XAUTUSDT&limit=5000",
        "binance_usdm_public_ws": "https://fapi.binance.com/fapi/v1/depth?symbol=XAUTUSDT&limit=1000",
    }
    url = urls[spec["id"]]
    try:
        async with asyncio.timeout(10), httpx.AsyncClient(follow_redirects=False) as client:
            async with client.stream("GET", url, headers={"Accept-Encoding": "identity"}) as response:
                code = response.status_code
                if code != 200:
                    state = "RATE_LIMITED" if code == 429 else "HTTP_ERROR"
                    if code in {401, 403, 418, 451}:
                        state = "PROVIDER_ACCESS_BLOCKED"
                    raise SourceError(state, code)
                if response.headers.get("Content-Encoding", "identity").lower() != "identity":
                    raise SourceError("UNEXPECTED_CONTENT_ENCODING")
                payload = bytearray()
                limit = min(8_000_000, store.chunk_bytes // 2)
                async for part in response.aiter_bytes():
                    if len(payload) + len(part) > limit:
                        raise SourceError("RESPONSE_LIMIT")
                    payload.extend(part)
    except httpx.ProxyError as exc:
        state = "NETWORK_POLICY_BLOCKED" if str(exc)[:3] in {"403", "407", "451"} else "TRANSPORT_FAILURE"
        raise SourceError(state) from None
    except (TimeoutError, httpx.TransportError):
        raise SourceError("TRANSPORT_FAILURE") from None
    connection = uuid4().hex
    chunk = store.append([Record(
        run_id, spec["id"], connection, "snapshot", instrument_key, 0, time_ns(),
        bytes(payload), {}, {"endpoint": url, "snapshot_role": "initial_rest", "symbol": "XAUTUSDT"},
    )], code_revision=code_revision)
    return {"connection_id": connection, "chunk": chunk}


async def collect(spec, store, *, instrument_key, code_revision, seconds, max_messages, _remaining=None):
    if not (60 <= seconds <= 120 or seconds == 900) or not 1 <= max_messages <= 10_000 or not instrument_key:
        raise ValueError("Capture requires an instrument key and bounded duration/messages")
    run_id = uuid4().hex
    connection_id = uuid4().hex
    batch = Batch(store, code_revision)
    kind = spec["venue"]
    request = (
        {"method": "SUBSCRIBE", "params": spec["topics"], "id": 1} if kind == "binance"
        else {"op": "subscribe", "args": spec["topics"]}
    )
    count = 0
    summary = "MESSAGE_CAP"
    task = None
    snapshot = None
    snapshot_state = None
    boundary_persisted = False
    uncommitted_frames = 0
    snapshot_task = None
    monitor = monitor_for(spec)
    pending = []
    pending_since = 0.0
    started = monotonic()
    budget = seconds if _remaining is None else _remaining

    def drain_depth():
        nonlocal snapshot, snapshot_state, snapshot_task, summary
        # The monitor consumes only committed frames, in their original order.
        batch.flush()
        if snapshot_task is not None and snapshot_task.done() and not snapshot_task.cancelled():
            snapshot, snapshot_state = finish_snapshot(snapshot_task, store, run_id, spec["id"], monitor)
            snapshot_task = None
        if not snapshot_state:
            for record in pending:
                if monitor.reason:
                    break
                monitor.observe(record.payload, record.local_receive_ts_ns)
        pending.clear()
        if snapshot_state or monitor.reason:
            if summary != "CANCELLED":
                summary = snapshot_state or "CONTINUITY_FAILURE"
            return True
        return False

    try:
        # Bybit Options uses the application heartbeat below.
        ping_interval = None if spec["id"] == "bybit_option_ws" else 20
        async with connect(spec["url"], open_timeout=min(8, budget), close_timeout=2,
                           max_size=1_048_576, max_queue=16, ping_interval=ping_interval) as ws:
            try:
                async with asyncio.timeout(max(0, budget - (monotonic() - started))):
                    await ws.send(json.dumps(request))
                    if kind == "bybit":
                        task = asyncio.create_task(heartbeat(ws))
                    elif monitor is not None:
                        snapshot_task = asyncio.create_task(
                            fetch_binance_snapshot(spec, store, run_id, instrument_key, code_revision)
                        )
                    while count < max_messages:
                        if pending:
                            wait = pending_since + DEPTH_BATCH_WAIT - monotonic()
                            if wait <= 0:
                                if drain_depth():
                                    break
                                continue
                            try:
                                async with asyncio.timeout(wait):
                                    message = await ws.recv()
                            except TimeoutError:
                                if drain_depth():
                                    break
                                continue
                        else:
                            message = await ws.recv()
                        received = time_ns()
                        payload = message.encode("utf-8") if isinstance(message, str) else message
                        record = Record(
                            run_id, spec["id"], connection_id, "ws_raw",
                            None if spec["topics"] == ["publicTrade.XAUT"] else instrument_key,
                            count, received, payload, {},
                            {"endpoint": spec["url"], "subscription": spec["topics"]},
                        )
                        batch.append(record)
                        count += 1
                        if monitor is not None:
                            if not pending:
                                pending_since = monotonic()
                            pending.append(record)
                            if (count <= 2 or len(pending) >= DEPTH_BATCH_SIZE
                                    or (snapshot_task is not None and snapshot_task.done())) and drain_depth():
                                break
                            # Let the snapshot and other receivers progress.
                            await asyncio.sleep(0)
                    if pending:
                        drain_depth()
                    if snapshot_task is not None:
                        try:
                            await snapshot_task
                        except SourceError:
                            pass
                        snapshot, snapshot_state = finish_snapshot(snapshot_task, store, run_id, spec["id"], monitor)
                        if snapshot_state:
                            summary = snapshot_state
                        elif monitor.reason:
                            summary = "CONTINUITY_FAILURE"
            finally:
                for background in (task, snapshot_task):
                    if background is not None:
                        background.cancel()
                        await asyncio.gather(background, return_exceptions=True)
    except (InvalidProxyStatus, InvalidStatus) as exc:
        code = exc.response.status_code
        if isinstance(exc, InvalidProxyStatus):
            state = "NETWORK_POLICY_BLOCKED" if code in {403, 407, 451} else "TRANSPORT_FAILURE"
        elif code == 429:
            state = "RATE_LIMITED"
        else:
            state = "PROVIDER_ACCESS_BLOCKED" if code in {401, 403, 418, 451} else "HTTP_ERROR"
        raise SourceError(state, code) from None
    except TimeoutError:
        summary = "DEADLINE" if monotonic() - started >= budget else "TRANSPORT_FAILURE"
    except asyncio.CancelledError:
        summary = "CANCELLED"
        raise
    except (OSError, WebSocketException):
        summary = "TRANSPORT_FAILURE"
    except QuotaExceeded:
        summary = "QUOTA_EXHAUSTED"
        uncommitted_frames = len(batch.records)
    except ValueError:
        summary = "CAPTURE_ERROR"
        raise
    finally:
        if summary != "QUOTA_EXHAUSTED":
            try:
                if pending:
                    drain_depth()
                if count:
                    batch.append(Record(
                        run_id, spec["id"], connection_id, "boundary", instrument_key,
                        count, time_ns(), summary.encode(), {}, {"endpoint": spec["url"]},
                    ))
                    batch.flush()
                    boundary_persisted = True
            except QuotaExceeded:
                summary = "QUOTA_EXHAUSTED"
                uncommitted_frames = sum(record.channel == "ws_raw" for record in batch.records)
    return {
        "run_id": run_id, "connection_id": connection_id, "source_id": spec["id"],
        "received_frames": count, "chunks": batch.chunks, "stop_reason": summary,
        "boundary_persisted": boundary_persisted, "uncommitted_frames": uncommitted_frames,
        "snapshot": snapshot, "snapshot_state": snapshot_state,
        "elapsed_seconds": round(monotonic() - started, 6), "message_cap": max_messages,
        "book": None if monitor is None else {
            "reason": monitor.reason, "valid_updates": monitor.valid_updates,
            "first_valid_receive_ns": monitor.first_valid_ns, "last_valid_receive_ns": monitor.last_valid_ns,
        },
    }


async def collect_sources(streams, store, *, code_revision, seconds, max_messages, max_reconnects, allow_soak=False):
    if not (1 <= len(streams) <= 8 and 0 <= max_reconnects <= 3):
        raise ValueError("Invalid number of streams or retries")
    if not (60 <= seconds <= 120 or seconds == 900 and allow_soak):
        raise ValueError("A 900-second soak requires explicit authorization")
    if not 1 <= max_messages <= 10_000:
        raise ValueError("Invalid message cap")
    deadline = monotonic() + seconds
    blocked = {}

    async def service(spec, instrument_key):
        host = urlsplit(spec["url"]).hostname
        sessions = []
        remaining_messages = max_messages
        stop = "DEADLINE"
        for attempt in range(max_reconnects + 1):
            if host in blocked:
                stop = blocked[host]
                break
            remaining = deadline - monotonic()
            if remaining <= 0 or remaining_messages <= 0:
                break
            try:
                report = await collect(
                    spec, store, instrument_key=instrument_key, code_revision=code_revision,
                    seconds=seconds, max_messages=remaining_messages, _remaining=remaining,
                )
            except SourceError as exc:
                report = {"source_id": spec["id"], "stop_reason": exc.state, "http_status": exc.status,
                          "received_frames": 0}
            except sqlite3.OperationalError as exc:
                if getattr(exc, "sqlite_errorcode", None) not in {sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED}:
                    raise
                # A contended manifest must not cancel unrelated capture tasks.
                report = {"source_id": spec["id"], "stop_reason": "STORAGE_BUSY",
                          "received_frames": 0}
            except (OSError, ValueError) as exc:
                report = {"source_id": spec["id"], "stop_reason": "STORAGE_OR_CAPTURE_ERROR",
                          "error_type": type(exc).__name__, "received_frames": 0}
            sessions.append(report)
            remaining_messages -= report["received_frames"]
            stop = report["stop_reason"]
            if stop in {"NETWORK_POLICY_BLOCKED", "PROVIDER_ACCESS_BLOCKED", "RATE_LIMITED"}:
                blocked[host] = stop
            if stop not in {"TRANSPORT_FAILURE", "CONTINUITY_FAILURE"} or attempt == max_reconnects:
                break
            await asyncio.sleep(min(2**attempt, max(0, deadline - monotonic())))
        return {"source_id": spec["id"], "topic": spec["topics"][0], "sessions": sessions, "stop_reason": stop}

    started = monotonic()
    results = await asyncio.gather(*(service(spec, instrument) for spec, instrument in streams))
    return {"elapsed_seconds": round(monotonic() - started, 6), "seconds_requested": seconds, "streams": results}
