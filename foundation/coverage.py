"""Read-only, sample-scoped coverage evidence on retained authorized artifacts."""

from collections import defaultdict
from datetime import date, datetime, timezone
import csv
from io import BytesIO, TextIOWrapper
from decimal import Decimal
from functools import lru_cache
import gzip
from hashlib import file_digest, sha256
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
import re
import sqlite3
import zipfile

import pyarrow as pa
import pyarrow.parquet as pq

from .local_paths import authorized_path
from .alignment import (BookAsOf, CLOCK_UNCERTAINTY_NS, MINUTE_NS, PUBLICATION_LAG_NS,
                        closed_minutes, publication_fresh_at, tapes_by_minute, valid_bbo)
from .depth import SCHEMAS as DEPTH_SCHEMAS
from .derivatives import SCHEMAS as STATE_SCHEMAS, instrument_row, rows as derivative_rows
from .derive import option_instrument, option_ticker
from .historical import ARCHIVE_TRADE_SCHEMA, BAR_SCHEMA, archive_records
from .raw import payload_of
from .replay import replay_books
from .trades import TRADE_SCHEMA, public_trade, unique_trade_rows

SCHEMAS = {
    **DEPTH_SCHEMAS, **STATE_SCHEMAS, "trades": TRADE_SCHEMA, "option_trades": TRADE_SCHEMA,
    "historical/bars": BAR_SCHEMA, "historical/trades": ARCHIVE_TRADE_SCHEMA,
    "live/bars": BAR_SCHEMA, "live/spot_rest_bbo": DEPTH_SCHEMAS["bbo"],
    "live/bar_tape_comparisons": pa.schema([
        ("raw_ref", pa.string()), ("instrument_key", pa.string()), ("tape_raw_refs", pa.list_(pa.string())),
        ("event_ts_ns", pa.int64()), ("receive_ts_ns", pa.int64()), ("ohlc_matches", pa.bool_()),
        ("volume_matches", pa.bool_()),
    ]),
}

OPTIONAL_LEGACY = {
    "input_ready_ts_ns", "end_input_ready_ts_ns", "stream_epoch", "input_role", "bbo_eligible", "ofi_eligible", "level_observed_ready_ts_ns",
    "level_observed_raw_ref", "native_quote_ts_ns", "matching_engine_book_ts_ns", "transport_lag_ns",
    "observed_book_recency_ns", "book_raw_ref", "spread", "spread_bps", "executable_displayed_bid_size",
    "executable_displayed_ask_size",
}
CAPABILITY_TABLES = {
    "instrument_meta": {"instruments"}, "dated_futures_discovery": {"instruments"}, "option_meta": {"instruments"},
    "bars": {"historical/bars", "live/bars"}, "historical_bars": {"historical/bars"},
    "trades": {"historical/trades", "trades"}, "signed_trades": {"historical/trades", "trades"},
    "historical_trades": {"historical/trades"}, "option_trades": {"option_trades"},
    "bbo": {"bbo", "live/spot_rest_bbo"}, "cross_venue_quotes": {"bbo", "live/spot_rest_bbo"},
    "l2_snapshot": {"book_updates"}, "l2_delta": {"book_updates"}, "option_l2": {"option_book_updates"},
    "mark_index": {"futures_state"}, "funding": {"futures_state"}, "oi": {"futures_state"},
    "option_chain": {"option_chain"}, "option_quotes": {"option_chain"},
    "option_iv_greeks": {"option_chain"}, "option_oi": {"option_chain"},
}


def verify_digest(path, expected):
    with path.open("rb") as source:
        if file_digest(source, "sha256").hexdigest() != expected:
            raise ValueError(f"Coverage checksum mismatch: {path.name}")


def fresh(published, received, anchor):
    return publication_fresh_at(published, received, anchor, max_lag_ns=PUBLICATION_LAG_NS,
                                clock_uncertainty_ns=CLOCK_UNCERTAINTY_NS)


def instrument_parts(key):
    venue, market, symbol, metadata = key.split(":", 3)
    if (venue not in {"binance", "bybit", "derive"} or not re.fullmatch(r"[a-f0-9]{64}", metadata)
            or not re.fullmatch(r"XAUT(?:USDT(?:-[0-9A-Z]+)?|PERP|-[0-9A-Z.-]+)", symbol)):
        raise ValueError("Invalid instrument identity")
    return venue, market, symbol


def role_matches(source, row):
    venue, market, symbol = instrument_parts(row["instrument_key"])
    if not (source.startswith(venue) or f"+{venue}" in source):
        return False
    parts = source.split(":")
    if len(parts) > 1 and parts[1] in {"spot", "perpetual", "option", "dated_future", "linear"}:
        markets = {"perpetual", "dated_future"} if parts[1] == "linear" else {parts[1]}
        if market not in markets:
            return False
    return not (len(parts) > 2 and parts[2].startswith("XAUT") and parts[2] != symbol)


class ArtifactEvidence:
    def __init__(self, evidence, *, root=None, local_index=None):
        if "storage" not in evidence:
            raise ValueError("Artifact verification requires the authorized raw storage and index")
        storage = evidence["storage"]
        self.recorded_root = storage["root"]
        self.root = Path(root if root is not None else self.recorded_root).resolve(strict=True)
        self.artifacts = {}
        self.paths = {}
        self.catalog = {}
        if local_index is None:
            raw_index = storage["raw_index"]
            path = self.path(raw_index["path"])
            verify_digest(path, raw_index["sha256"])
            self.raw_index = json.loads(path.read_text(encoding="utf-8"))
            if len(self.raw_index) != raw_index["records"]:
                raise ValueError("Invalid raw index count")
        else:
            self.raw_index = local_index
        index_paths = {h: self.path(entry["path"]) for h, entry in self.raw_index.items()}
        self.streams = defaultdict(list)
        self.replay_checked = set()
        for manifest in sorted(self.root.rglob("manifest.sqlite3")):
            manifest = authorized_path(self.root, manifest, recorded_root=self.root)
            with sqlite3.connect(manifest.as_uri() + "?mode=ro", uri=True) as db:
                for h, filename, size, count, run, source, connection, seq, permission in db.execute(
                        """SELECT sha256,path,bytes,records,run_id,source_id,connection_id,
                                  seq_first,permission_status FROM chunks"""):
                    if permission != "authorized" or h not in self.raw_index:
                        continue
                    chunk = manifest.parent / "raw" / filename
                    if chunk == index_paths[h]:
                        if filename != f"{h}.jsonl.gz" or count != self.raw_index[h]["envelopes"]:
                            raise ValueError("Invalid raw catalog")
                        self.catalog[h] = (index_paths[h], size, count, run, source, connection)
                    self.streams[run, source, connection].append((seq, h))
        if self.catalog.keys() != self.raw_index.keys():
            raise ValueError("Raw index has missing authorized lineage")
        for artifact in evidence["artifacts"]:
            key = artifact["id"]
            path = self.path(artifact["path"])
            if key in self.artifacts or path in self.paths or type(artifact["records"]) is not int or artifact["records"] <= 0:
                raise ValueError("Invalid coverage artifact declaration")
            verify_digest(path, artifact["sha256"])
            self.artifacts[key] = {**artifact, "path": str(path)}
            self.paths[path] = key
            if path.suffix == ".parquet":
                kind, _, _ = self.partition(path)
                parquet = pq.ParquetFile(path)
                schema = parquet.schema_arrow
                optional = OPTIONAL_LEGACY | ({"kind"} if kind in {"bbo", "live/spot_rest_bbo"} else set())
                if parquet.metadata.num_rows != artifact["records"] or any(
                        (field.name not in schema.names and field.name not in optional)
                        or (field.name in schema.names and schema.field(field.name).type != field.type)
                        for field in SCHEMAS[kind]):
                    raise ValueError(f"Coverage schema or record count mismatch: {key}")
            elif path.name.endswith(".jsonl.gz") and artifact["sha256"] in self.catalog:
                envelope, body = self.raw(f"{artifact['sha256']}:0")
                count = envelope["provenance"].get("records")
                if key == "archive:bybit:trades":
                    count = len(self.bybit_archive(f"{artifact['sha256']}:0"))
                if (sha256(body).hexdigest() != artifact.get("original_archive_sha256")
                        or count != artifact["records"]):
                    raise ValueError("Raw archive lineage mismatch")
            elif path.suffix == ".zip" and key == "archive:perpetual:executions":
                token, filename = authorized_path(self.root, path.with_name(path.name + ".CHECKSUM"), recorded_root=self.root).read_text().split()
                if filename.lstrip("*") != path.name or token.lower() != artifact["sha256"]:
                    raise ValueError("Execution checksum mismatch")
                with zipfile.ZipFile(path) as archive:
                    member, = archive.infolist()
                    if not member.filename.endswith(".csv") or member.file_size > 64_000_000:
                        raise ValueError("Unexpected executions archive")
                    with archive.open(member) as data:
                        if sum(1 for _ in csv.DictReader(TextIOWrapper(data, encoding="utf-8-sig"))) != artifact["records"]:
                            raise ValueError("Execution archive count mismatch")
            else:
                raise ValueError(f"Unsupported coverage artifact type: {key}")
        self.metadata = defaultdict(list)
        for path, key in self.paths.items():
            if path.suffix == ".parquet" and self.partition(path)[0] == "instruments":
                for _, row in self.rows(key):
                    self.metadata[row["instrument_key"]].append(row)

    def path(self, path):
        candidate = Path(path)
        if candidate.is_absolute() and candidate.is_relative_to(self.root):
            return authorized_path(self.root, path, recorded_root=self.root)
        return authorized_path(self.root, path, recorded_root=self.recorded_root)

    def partition(self, path):
        parts = path.relative_to(self.root).parts
        try:
            start = parts.index("normalized") + 1
            venue = next(i for i in range(start, len(parts)) if parts[i].startswith("venue="))
            kind = "/".join(parts[start:venue])
            if kind not in SCHEMAS or not parts[venue + 1].startswith("market_type="):
                raise ValueError
            return kind, parts[venue].split("=")[1], parts[venue + 1].split("=")[1]
        except (StopIteration, ValueError, IndexError):
            raise ValueError("Unexpected normalized partition") from None

    @lru_cache(maxsize=64)
    def chunk(self, h):
        if h not in self.catalog:
            raise ValueError("Missing raw lineage")
        path, size, count, run, source, connection = self.catalog[h]
        data = path.read_bytes()
        if len(data) != size or sha256(data).hexdigest() != h:
            raise ValueError("Raw lineage checksum mismatch")
        with gzip.GzipFile(fileobj=pa.BufferReader(data)) as compressed:
            contents = compressed.read(16 * 1024**2 + 1)
        if len(contents) > 16 * 1024**2:
            raise ValueError("Raw chunk expansion limit")
        lines = contents.splitlines()
        if len(lines) != count:
            raise ValueError("Raw lineage count mismatch")
        entries = []
        for line in lines:
            e = json.loads(line)
            if (e["run_id"], e["source_id"], e["connection_id"]) != (run, source, connection):
                raise ValueError("Raw lineage stream mismatch")
            entries.append((e, payload_of(e)))
        return entries

    def raw(self, ref):
        if not isinstance(ref, str) or not re.fullmatch(r"[a-f0-9]{64}:[0-9]+", ref):
            raise ValueError("Invalid raw lineage reference")
        h, offset = ref.split(":")
        entries = self.chunk(h)
        if int(offset) >= len(entries):
            raise ValueError("Raw lineage offset out of bounds")
        return entries[int(offset)]

    def raw_stream(self, session):
        source = session["id"]
        stream = self.streams[session["run_id"], source, session["connection_id"]]
        if not stream:
            raise ValueError("Missing capture stream")
        last = -1
        for _, h in sorted(set(stream)):
            for i, (envelope, body) in enumerate(self.chunk(h)):
                if envelope["ingest_seq"] != last + 1:
                    raise ValueError("Invalid capture order")
                last = envelope["ingest_seq"]
                yield f"{h}:{i}", envelope, body

    @lru_cache(maxsize=16)
    def metadata_rows(self, ref, venue, market):
        e, body = self.raw(ref)
        native = json.loads(body)
        if venue == "derive":
            rows = [option_instrument(native["result"], ref, e)]
        else:
            entries = native["symbols"] if venue == "binance" else native["result"]["list"]
            rows = [instrument_row(item, ref, e, venue=venue, market_type=market) for item in entries]
        return {row["instrument_key"]: row for row in rows if row is not None}

    def rows(self, key):
        artifact = self.artifacts[key]
        path = Path(artifact["path"])
        if path.suffix != ".parquet":
            return
        kind, venue, market = self.partition(path)
        for batch in pq.ParquetFile(path).iter_batches(batch_size=4096):
            for row in batch.to_pylist():
                try:
                    instrument = instrument_parts(row["instrument_key"])
                except (ValueError, TypeError, AttributeError):
                    raise ValueError("Coverage row has invalid instrument metadata") from None
                if instrument[:2] != (venue, market):
                    raise ValueError("Coverage row does not belong to its partition")
                e, _ = self.raw(row["raw_ref"])
                receive = row.get("receive_ts_ns")
                for ref in (row.get("book_raw_ref"), row.get("end_raw_ref"), row.get("level_observed_raw_ref"),
                            *(row.get("tape_raw_refs") or [])):
                    if ref is not None:
                        linked, _ = self.raw(ref)
                        if linked["instrument_key"] not in {None, row["instrument_key"]}:
                            raise ValueError("Coverage secondary lineage identity mismatch")
                if (e["schema_version"] != 1 or e["receive_clock_source"] != "system_utc"
                        or e["instrument_key"] not in {None, row["instrument_key"]}
                        or (receive is not None and receive != e["local_receive_ts_ns"])
                        or (row.get("connection_id") is not None and row["connection_id"] != e["connection_id"])
                        or (kind != "instruments" and not e["source_id"].startswith(venue))):
                    raise ValueError("Coverage raw lineage identity or clock mismatch")
                if kind == "instruments":
                    observed = self.metadata_rows(row["raw_ref"], venue, market).get(row["instrument_key"])
                    fields = ("base", "quote", "settle", "symbol", "metadata_sha256", "expiry_ts_ns", "strike", "option_type")
                    if observed is None or any(observed[field] != row[field] for field in fields):
                        raise ValueError("Instrument metadata does not match native evidence")
                yield kind, row

    def rows_from(self, entries):
        for entry in entries:
            yield from self.rows(self.paths[self.path(entry["path"])])

    def replay(self, session):
        key = session["instrument_key"]
        venue, market, symbol = instrument_parts(key)
        if key not in self.metadata:
            raise ValueError("Replay instrument metadata unavailable")
        protocol = "bybit" if venue == "bybit" else "binance_spot" if market == "spot" else "binance_usdm"
        snapshots = ()
        info = session.get("snapshot_artifact")
        if info:
            ref = info["chunk"] + ":0"
            e, body = self.raw(ref)
            if e["connection_id"] != info["connection_id"]:
                raise ValueError("Snapshot connection mismatch")
            snapshots = [(ref, e, body)]
        for row, book, message in replay_books(self.raw_stream(session), protocol=protocol, symbol=symbol,
                                               instrument_key=key, initial_snapshots=snapshots):
            for side in ("bid", "ask"):
                top = row[f"best_{side}"]
                price = Decimal(top) if top is not None else None
                row[f"best_{side}"] = price
                row[f"{side}_size"] = getattr(book, f"level_{side}").get(price)
            yield row

    @lru_cache(maxsize=32)
    def archive(self, path, key, kind, raw_ref=None):
        day = date.fromisoformat(path)
        venue, market, _ = instrument_parts(key)
        if venue != "binance":
            return []
        ref = raw_ref
        if ref is None:
            ref = self.artifacts[f"archive:{market}:{kind}"]["sha256"] + ":0"
        e, body = self.raw(ref)
        if e["instrument_key"] != key:
            raise ValueError("Historical instrument mismatch")
        return list(archive_records(e, ref, body, day=day, market=market, kind=kind,
                                    max_rows=e["provenance"]["records"], quantity_unit="XAUT"))

    @lru_cache(maxsize=32)
    def native_trades(self, ref, key):
        e, body = self.raw(ref)
        venue, market, symbol = instrument_parts(key)
        payload = json.loads(body)
        if venue == "derive":
            return {}
        protocol = "bybit" if venue == "bybit" else "binance_spot" if market == "spot" else "binance_usdm"
        payload = payload.get("data", payload) if venue == "binance" else payload
        return {t.native_id: t for t in public_trade(payload, protocol=protocol, symbol=symbol)}

    def trade_matches(self, row):
        t = self.native_trades(row["raw_ref"], row["instrument_key"]).get(row["native_trade_id"])
        return t is not None and (
            t.scope, t.event_time, t.publish_time, t.price, t.quantity, t.side, t.aggregation
        ) == tuple(row[field] for field in (
            "native_id_scope", "event_ts_ns", "exchange_publish_ts_ns", "price", "quantity", "taker_side",
            "aggregation",
        ))

    @lru_cache(maxsize=2)
    def bybit_archive(self, ref):
        e, body = self.raw(ref)
        provenance = e["provenance"]
        if (e["source_id"] != "bybit_archive_trade" or provenance.get("timestamp_unit") != "decimal_seconds"
                or sha256(body).hexdigest() != provenance["archive_sha256"]):
            raise ValueError("Invalid Bybit archive provenance")
        day = date.fromisoformat(provenance["utc_date"])
        symbol = "XAUTUSDT"
        if provenance["endpoint"] != f"https://public.bybit.com/trading/{symbol}/{symbol}{day}.csv.gz":
            raise ValueError("Unexpected Bybit archive endpoint")
        start = int(datetime(day.year, day.month, day.day, tzinfo=timezone.utc).timestamp()) * 10**9
        with gzip.GzipFile(fileobj=BytesIO(body)) as src:
            data = src.read(32 * 1024**2 + 1)
        if len(data) > 32 * 1024**2:
            raise ValueError("Bybit archive expansion limit")
        result = {}
        identities = set()
        for line, item in enumerate(csv.DictReader(TextIOWrapper(BytesIO(data), encoding="utf-8-sig")), 2):
            ts = Decimal(item["timestamp"]) * 10**9
            price, size = Decimal(item["price"]), Decimal(item["size"])
            uid, side = item["trdMatchID"], item["side"].upper()
            if (item["symbol"] != symbol or not start <= ts < start + 86400 * 10**9 or ts != int(ts)
                    or not uid or uid in identities or side not in {"BUY", "SELL"} or min(price, size) <= 0):
                raise ValueError("Invalid Bybit trade archive row")
            identities.add(uid)
            result[line] = {"event_ts_ns": int(ts), "price": price, "quantity": size, "native_trade_id": uid,
                            "taker_side": side, "archive_sha256": provenance["archive_sha256"],
                            "instrument_key": e["instrument_key"], "timestamp_unit": "decimal_seconds",
                            "receive_ts_ns": None, "available_ts_ns": None}
        return result

    @lru_cache(maxsize=12)
    def historical_rows(self, key, raw_ref, table):
        env, payload = self.raw(raw_ref)
        provenance = env["provenance"]
        if env["source_id"] in {"binance_archive_execution","bybit_archive_trade_import"}:
            from .imported_trades import imported_trades
            if env["instrument_key"] != key or table != "historical/trades":
                return {}
            archive_type = "binance-executions" if env["source_id"].startswith("binance") else "bybit-trades"
            return {row["csv_line"]: row for row in imported_trades(
                payload,archive_type=archive_type,day=date.fromisoformat(provenance["utc_date"]),
                instrument_key=key,raw_ref=raw_ref,expected_sha=provenance["archive_sha256"])}
        venue, market, _ = instrument_parts(key)
        if venue == "bybit" and table == "historical/trades":
            return self.bybit_archive(raw_ref)
        if venue != "binance":
            return {}
        e, _ = self.raw(raw_ref)
        kind = "klines" if table.endswith("/bars") else "aggTrades"
        day = e["run_id"].rsplit(":", 1)[-1]
        return {row["csv_line"]: row for row in self.archive(day, key, kind, raw_ref)}

    @lru_cache(maxsize=32)
    def closed_bar_rows(self, ref, key):
        e, body = self.raw(ref)
        protocol = "bybit" if key.startswith("bybit:") else "binance_usdm"
        return {row["event_ts_ns"]: row for row in closed_minutes(
            json.loads(body), protocol=protocol, symbol="XAUTUSDT", raw_ref=ref, instrument_key=key,
            request_url=e["provenance"].get("url"), receive_ns=e["local_receive_ts_ns"],
            safety_ns=CLOCK_UNCERTAINTY_NS,
        )}

    def observation_count(self, claim):
        cap = claim["capability"]
        tables = CAPABILITY_TABLES.get(cap, set())
        if cap == "cross_venue_quotes":
            return 0  # Paired windows are evaluated separately, from replay and both raw tapes.
        unique = set()
        for key in claim.get("artifact_refs", []):
            if key not in self.artifacts:
                raise ValueError("Missing coverage artifact declaration")
            path = Path(self.artifacts[key]["path"])
            if path.suffix != ".parquet" or self.partition(path)[0] not in tables:
                continue
            for table, row in self.rows(key):
                identity = row["instrument_key"]
                if not role_matches(claim["source"], row) or identity not in self.metadata:
                    continue
                if cap == "option_quotes" and claim.get("sample_display_only"):
                    bid, ask, bid_size, ask_size = (row[k] for k in ("bid_price", "ask_price", "bid_size", "ask_size"))
                    if not (valid_bbo(dict(best_bid=bid, best_ask=ask, bid_size=bid_size, ask_size=ask_size))
                            and self.derivative_matches(row, table)):
                        continue
                elif not self.supports(cap, table, row):
                    continue
                unique.add((row["raw_ref"], identity, row.get("csv_line"), row.get("native_trade_id")))
        return len(unique)

    def supports(self, cap, table, row):
        if table.startswith("historical/"):
            native = self.historical_rows(row["instrument_key"], row["raw_ref"], table).get(row["csv_line"])
            if native is None or any(row[k] != v for k, v in native.items()):
                return False
        if table == "instruments":
            return (row["base"] == "XAUT" and (cap == "instrument_meta"
                    or cap == "option_meta" and row["market_type"] == "option" and row["strike"] > 0
                    or cap == "dated_futures_discovery" and row["market_type"] == "dated_future"
                    and row["expiry_ts_ns"] is not None))
        if table in {"historical/trades", "trades", "option_trades"}:
            if table != "historical/trades" and not self.trade_matches(row):
                return False
            return (row["price"] > 0 and row["quantity"] > 0 and row["event_ts_ns"] >= 0
                    and (cap != "signed_trades" or row["taker_side"] in {"BUY", "SELL"}))
        if table in {"historical/bars", "live/bars"}:
            return table == "historical/bars" or row == self.closed_bar_rows(
                row["raw_ref"], row["instrument_key"]).get(row["event_ts_ns"])
        if table in {"bbo", "live/spot_rest_bbo"}:
            return row["raw_ref"] in self.replay_checked and valid_bbo(row) and row.get("input_ready_ts_ns") is not None and fresh(
                row.get("publish_ts_ns"), row["receive_ts_ns"], row["input_ready_ts_ns"])
        if table in {"book_updates", "option_book_updates"}:
            return (row["raw_ref"] in self.replay_checked and (row["kind"], row["state"]) in {("snapshot", "RECOVERING"), ("snapshot", "VALID_REPLAY"),
                                                     ("delta", "VALID_REPLAY")}
                    and (cap != "l2_snapshot" or row["kind"] == "snapshot")
                    and (cap != "l2_delta" or row["kind"] == "delta")
                    and row["price"] > 0 and row["absolute_size"] >= 0)
        if table == "futures_state":
            if not self.derivative_matches(row, table):
                return False
            field = {"mark_index": "index_price", "funding": "funding_rate", "oi": "open_interest"}[cap]
            return row[field] is not None and (cap != "mark_index" or row["mark_price"] is not None)
        if table == "option_chain":
            if not self.derivative_matches(row, table):
                return False
            if cap == "option_quotes":
                return (row["quality"] == "VALID_QUOTE" and row.get("native_quote_ts_ns") is not None
                        and row["quote_age_ns"] is not None and row["quote_age_ns"] >= 0)
            fields = {"option_chain": ("mark_price",), "option_iv_greeks": ("mark_iv", "delta", "gamma", "vega", "theta"),
                      "option_oi": ("open_interest",)}[cap]
            return all(row[field] is not None for field in fields) and (
                cap != "option_oi" or row["open_interest"] > 0)
        return False


    def derivative_matches(self, row, table):
        key, ref = row["instrument_key"], row["raw_ref"]
        venue, _, symbol = instrument_parts(key)
        e, body = self.raw(ref)
        metadata = self.metadata[key][0]
        if e["instrument_key"] is None:
            url = urlsplit(e["provenance"].get("endpoint", ""))
            query = parse_qs(url.query)
            if (e["source_id"], venue, table, url.scheme, url.netloc, url.path) != (
                    "bybit_option_chain_scoped", "bybit", "option_chain", "https",
                    "api.bybit.com", "/v5/market/tickers") or query.get("category") != ["option"] or (
                    query.get("baseCoin") != ["XAUT"]):
                return False
            # This REST envelope is a chain. The decoder below selects the matching native symbol.
            e = {**e, "instrument_key": key}
        if venue == "derive":
            native = json.loads(body)
            if "result" not in native or not isinstance(native["result"], dict):
                return False
            candidates = [option_ticker(native["result"], ref, e, metadata)]
        else:
            candidates = derivative_rows([(ref, e, body)], table=table,
                                         protocol="bybit" if venue == "bybit" else "binance_usdm",
                                         symbol=symbol, instrument_key=key, metadata=metadata)
        comparison = (("mark_price", "index_price", "funding_rate", "open_interest", "premium",
                       "event_ts_ns", "publish_ts_ns", "symbol") if table == "futures_state" else
                      ("bid_price", "ask_price", "bid_size", "ask_size", "mark_price", "mark_iv", "bid_iv",
                       "ask_iv", "delta", "gamma", "vega", "theta", "open_interest", "event_ts_ns",
                       "publish_ts_ns", "quote_age_ns", "symbol"))
        return any(all(candidate.get(field) == row.get(field) for field in comparison) for candidate in candidates)


def paired_instruments(audit, owner, others):
    if len(others) != 1 or owner not in audit.metadata or others[0] not in audit.metadata:
        return False
    a, b = (audit.metadata[key][0] for key in (owner, others[0]))
    terms = ("base", "quote", "settle", "market_type")
    return ({a["venue"], b["venue"]} == {"binance", "bybit"}
            and all(a[t] == b[t] for t in terms)
            and tuple(a[t] for t in terms) == ("XAUT", "USDT", "USDT", "perpetual"))


def replayed_scope_inputs(audit, soak):
    books = defaultdict(list)
    for s in soak["sessions"]:
        if "depth@" not in s["topic"] and not s["topic"].startswith("orderbook."):
            continue
        key = s["instrument_key"]
        rows = list(audit.replay(s))
        bbo = {row["raw_ref"]: row for row in rows if row["state"] == "VALID_REPLAY" and valid_bbo(row)}
        paths = [p for p in soak["depth_artifacts"][key] if "/normalized/bbo/" in p["path"]]
        stored = {r["raw_ref"]: r for _, r in audit.rows_from(paths) if r["connection_id"] == s["connection_id"]}
        fields = ("best_bid", "best_ask", "bid_size", "ask_size", "receive_ts_ns",
                  "input_ready_ts_ns", "publish_ts_ns", "event_ts_ns")
        if any(ref not in bbo or any(r[field] != bbo[ref][field] for field in fields) for ref, r in stored.items()):
            raise ValueError("Listed BBO is inconsistent with raw replay")
        update_table = "option_book_updates" if key.split(":")[1] == "option" else "book_updates"
        update_paths = [p for p in soak["depth_artifacts"][key] if f"/normalized/{update_table}/" in p["path"]]
        by_ref = {row["raw_ref"]: row for row in rows}
        bootstrap_refs = {row["raw_ref"] for row in rows if row["input_role"] == "rest_bootstrap"}
        native_levels = {}
        for _, r in audit.rows_from(update_paths):
            if r["connection_id"] != s["connection_id"] and r["raw_ref"] not in bootstrap_refs:
                continue
            event = by_ref.get(r["raw_ref"])
            if event is None or any(r[f] != event[f] for f in ("kind", "state", "sequence", "input_ready_ts_ns")):
                raise ValueError("Normalized book update does not match replayed state")
            identity = (r["raw_ref"], r["side"])
            if identity not in native_levels:
                _, body = audit.raw(r["raw_ref"])
                native = json.loads(body)
                side = r["side"]
                if key.startswith("bybit:"):
                    levels = native["data"]["b" if side == "bid" else "a"]
                elif r["kind"] == "snapshot":
                    levels = native["bids" if side == "bid" else "asks"]
                else:
                    levels = native.get("data", native)["b" if side == "bid" else "a"]
                native_levels[identity] = {(Decimal(p), Decimal(q)) for p, q in levels}
            if (r["price"], r["absolute_size"]) not in native_levels[identity]:
                raise ValueError("Normalized price or size does not match the native update")
            audit.replay_checked.add(r["raw_ref"])
        audit.replay_checked.update(stored)
        # Exclude reconstructed quotes absent from the normalized artifact.
        masked = [r if r["raw_ref"] in stored else dict(r, best_bid=None) for r in rows]
        books[key].append(BookAsOf(masked, instrument_key=key))

    trades = {}
    for key, paths in soak["trade_artifacts"].items():
        entries = [r for table, r in audit.rows_from(paths) if table == "trades" and r["instrument_key"] == key]
        if any(not audit.trade_matches(r) for r in entries):
            raise ValueError("Normalized trade does not match raw tape")
        trades[key] = list(unique_trade_rows(entries, max_trades=100_000))

    bars = {}
    for key, paths in soak["bar_artifacts"].items():
        tape = dict(tapes_by_minute(trades[key]))
        bars[key] = [r for table, r in audit.rows_from(paths) if table == "live/bars"
                     and r["instrument_key"] == key
                     and audit.supports("bars", table, r)
                     and tape.get((key, r["event_ts_ns"])) ==
                     tuple(r[f] for f in ("open", "high", "low", "close", "volume"))]
    return books, trades, bars


def rebuild_scopes(audit, evidence):
    soak = evidence.get("core_and_options_soak")
    if not soak:
        return {}
    books, trades, bars = replayed_scope_inputs(audit, soak)
    result = {}
    for name, scope in evidence.get("coverage_scopes", {}).items():
        if scope["mode"] != "sampled_anchor" or scope["clock"] != "local_receive_utc_ns":
            continue
        label, _, owner = name.removeprefix("final-perpetual:").partition(":")
        keys = scope["instrument_keys"]
        others = [key for key in keys if key != owner]
        if (label not in {"local", "closed", "paired", "cross"} or owner not in trades or owner not in keys
                or len(set(keys)) != len(keys) or (label in {"local", "closed"} and others)
                or (label in {"paired", "cross"} and not paired_instruments(audit, owner, others))):
            continue
        points = set()
        for row in trades[owner]:
            t = row["receive_ts_ns"]
            if (row["taker_side"] not in {"BUY", "SELL"} or not fresh(row["exchange_publish_ts_ns"], t, t)
                    or not any(book.at(t, require_delta=True) for book in books[owner])
                    or (others and not any(book.at(t, require_delta=True) for book in books[others[0]]))):
                continue
            if label in {"closed", "cross"} and not any(
                    0 <= t - bar["receive_ts_ns"] <= 70_000_000_000
                    and 0 <= t - bar["end_ts_ns"] <= 100_000_000_000
                    for bar in bars.get(owner, ())):
                continue
            points.add(t)
        result[name] = points
    return result


def historical_support(audit, window, capability, refs):
    if (window["clock"] != "event_utc_ns" or len(window["instrument_keys"]) != 1
            or not 0 < window["end_ns"] - window["start_ns"] <= 1440 * MINUTE_NS):
        return False
    key = window["instrument_keys"][0]
    start = window["start_ns"] // MINUTE_NS * MINUTE_NS
    end = start + 1440 * MINUTE_NS
    bars, tape, trade_clocks = [], defaultdict(Decimal), []
    # Scope overlap uses both the official minute sequence and evidence for each tape minute.
    for artifact in audit.artifacts:
        path = Path(audit.artifacts[artifact]["path"])
        if path.suffix != ".parquet" or audit.partition(path)[0] not in {"historical/bars", "historical/trades"}:
            continue
        if audit.partition(path)[1:] != instrument_parts(key)[:2]:
            continue
        for table, row in audit.rows(artifact):
            if row["instrument_key"] != key or not start <= row["event_ts_ns"] < end:
                continue
            if not audit.supports("bars" if table.endswith("/bars") else "signed_trades", table, row):
                continue
            if table.endswith("/bars"):
                bars.append(row)
            else:
                tape[row["event_ts_ns"] // MINUTE_NS * MINUTE_NS] += row["quantity"]
                trade_clocks.append(row["event_ts_ns"])
    claimed = (window["start_ns"], window["end_ns"])
    expected = ((start, end) if capability in {"bars", "historical_bars"}
                else (min(trade_clocks), max(trade_clocks) + 1) if trade_clocks else None)
    if expected is not None and capability in {"trades", "signed_trades", "historical_trades"}:
        # Legacy v2 manifests gave the last observed tick as an inclusive end.
        # The corrected observation is always half-open.
        matches_bounds = claimed in {expected, (expected[0], expected[1] - 1)}
    else:
        matches_bounds = claimed == expected
    exact = (len(bars) == 1440 and {row["event_ts_ns"] for row in bars}
             == set(range(start, end, MINUTE_NS))
             and all(tape[row["event_ts_ns"]] == row["volume"] for row in bars))
    if exact and matches_bounds and refs and capability in {"bars", "historical_bars", "trades", "signed_trades", "historical_trades"}:
        return expected
    return None


LIVE_CAPABILITIES = {"trades", "signed_trades", "bbo", "l2_snapshot", "l2_delta"}


def live_references_match(audit, evidence, claim, name, scope):
    label, _, owner = name.removeprefix("final-perpetual:").partition(":")
    soak = evidence["core_and_options_soak"]
    cap = claim["capability"]
    refs = set(claim.get("artifact_refs", []))
    def ids(paths, marker=None):
        return {audit.paths[audit.path(p["path"])] for p in paths if marker is None or marker in p["path"]}
    if cap in {"trades", "signed_trades"}:
        needed = ids(soak["trade_artifacts"][owner])
    elif cap == "bars" and label in {"closed", "cross"}:
        needed = ids(soak["bar_artifacts"][owner]) | ids(soak["trade_artifacts"][owner])
    elif cap == "bbo" or cap in {"l2_snapshot", "l2_delta"} or (
            cap == "cross_venue_quotes" and label in {"paired", "cross"}):
        needed = set()
        for key in scope["instrument_keys"]:
            paths = soak["depth_artifacts"][key]
            quotes = ids(paths, "/normalized/bbo/")
            updates = ids(paths, "/normalized/book_updates/") if cap.startswith("l2_") else quotes
            if not quotes or not updates:
                return False
            needed |= quotes | updates
    else:
        return False
    return bool(needed and needed <= refs)


def verified_projection(evidence):
    """Derive the observations consumed by the report, retaining rejected claims for audit."""
    audit = ArtifactEvidence(evidence)
    rebuilt = rebuild_scopes(audit, evidence)
    scopes = {}
    for k, value in evidence.get("coverage_scopes", {}).items():
        if value["mode"] == "sampled_anchor":
            if rebuilt.get(k):
                scopes[k] = {**value, "anchor_timestamps_ns": sorted(rebuilt[k])}
        elif value["mode"] == "closed_historical_archive":
            scopes[k] = value
    projected = []
    for claim in evidence["coverage_observations"]:
        count, windows = 0, []
        cap = claim["capability"]
        refs = claim.get("artifact_refs", [])
        claim_windows = claim.get("windows", [])
        declared = claim.get("record_count", 0)
        if refs and claim["source_reachable"] is True and type(declared) is int and declared > 0:
            if not claim_windows:
                count = audit.observation_count(claim)
            for window in claim_windows:
                name = window["scope"]
                scope = scopes.get(name)
                if (scope is None or window["clock"] != scope["clock"]
                        or set(window["instrument_keys"]) != set(scope["instrument_keys"])):
                    continue
                if name not in rebuilt:
                    count = audit.observation_count(claim)
                    bounds = historical_support(audit, window, cap, refs) if count == declared else None
                    if not bounds:
                        count = 0
                        continue
                    windows.append({**window, "start_ns": bounds[0], "end_ns": bounds[1], "quality_verified": True})
                    continue
                points = rebuilt[name]
                prior_points = set(evidence["coverage_scopes"][name]["anchor_timestamps_ns"])
                a, b = window["start_ns"], window["end_ns"]
                if (not prior_points or declared != len(prior_points) or a != min(prior_points)
                        or b != max(prior_points) + 1 or not points <= prior_points
                        or not live_references_match(audit, evidence, claim, name, scope)):
                    continue
                count += len(points)
                windows.append({**window, "start_ns": min(points), "end_ns": max(points) + 1,
                                "quality_verified": True})
        accepted = count > 0 and (bool(windows) if claim_windows else count == declared)
        sampled = accepted
        if cap == "option_quotes" and refs:
            observe = dict(claim, sample_display_only=True)
            sampled = audit.observation_count(observe) > 0
        status = ("EVIDENCE_NOT_VERIFIED" if declared > 0 and not accepted and not sampled else claim.get("status"))
        projected.append({
            **claim, "record_count": count, "declared_record_count": declared, "windows": windows,
            "real_sample_observed": sampled, "raw_persisted": accepted, "schema_normalized": accepted,
            "integrity_verified": accepted, "replay_verified": accepted and cap in
            {"bbo", "l2_snapshot", "l2_delta", "cross_venue_quotes", "option_l2"}, "status": status,
        })
    return {**evidence, "coverage_scopes": scopes, "coverage_observations": projected}
