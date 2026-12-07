"""Bounded raw capture for one configured public WebSocket connection."""

import asyncio
import json
from time import time_ns
from uuid import uuid4

import httpx
from websockets.asyncio.client import connect
from websockets.exceptions import InvalidProxyStatus, InvalidStatus, WebSocketException

from .archive import SourceError
from .raw import Record, canonical_json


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
            self.chunks.append(self.store.append(self.records, code_revision=self.code_revision))
        self.records.clear()
        self.size = 0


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


async def collect(spec, store, *, instrument_key, code_revision, seconds, max_messages):
    if not 60 <= seconds <= 120 or not 1 <= max_messages <= 10_000 or not instrument_key:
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
    try:
        async with connect(spec["url"], open_timeout=8, close_timeout=2, max_size=1_048_576, max_queue=16) as ws:
            try:
                async with asyncio.timeout(seconds):
                    await ws.send(json.dumps(request))
                    if kind == "bybit":
                        task = asyncio.create_task(heartbeat(ws))
                    elif any("@depth@" in topic for topic in spec["topics"]):
                        try:
                            snapshot = await fetch_binance_snapshot(spec, store, run_id, instrument_key, code_revision)
                        except SourceError as exc:
                            snapshot_state = exc.state
                    while count < max_messages:
                        message = await ws.recv()
                        received = time_ns()
                        payload = message.encode("utf-8") if isinstance(message, str) else message
                        batch.append(Record(
                            run_id, spec["id"], connection_id, "ws_raw", instrument_key,
                            count, received, payload, {},
                            {"endpoint": spec["url"], "subscription": spec["topics"]},
                        ))
                        count += 1
            finally:
                if task is not None:
                    task.cancel()
                    await asyncio.gather(task, return_exceptions=True)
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
        summary = "DEADLINE"
    except (OSError, WebSocketException):
        summary = "TRANSPORT_FAILURE"
    except ValueError:
        summary = "CAPTURE_ERROR"
        raise
    finally:
        if count:
            batch.append(Record(
                run_id, spec["id"], connection_id, "boundary", instrument_key,
                count, time_ns(), summary.encode(), {}, {"endpoint": spec["url"]},
            ))
            batch.flush()
    return {
        "run_id": run_id, "connection_id": connection_id, "source_id": spec["id"],
        "received_frames": count, "chunks": batch.chunks, "stop_reason": summary,
        "snapshot": snapshot, "snapshot_state": snapshot_state,
    }
