"""Bounded, checksum-first validation of one Binance XAUT daily archive."""

import csv
from datetime import date, datetime, time, timezone
from decimal import Decimal, InvalidOperation
import io
import re
from time import monotonic, time_ns
import zipfile

import httpx

from .book import ns_timestamp
from .raw import Record, digest


class SourceError(RuntimeError):
    def __init__(self, state, status=None):
        self.state = state
        self.status = status
        super().__init__(state if status is None else f"{state}: {status}")


def get_public(client, url, limit):
    deadline = monotonic() + 10
    try:
        with client.stream("GET", url, headers={"Accept-Encoding": "identity"},
                           follow_redirects=False, timeout=10) as response:
            status = response.status_code
            if status == 429:
                raise SourceError("RATE_LIMITED", status)
            if status in {401, 403, 418, 451}:
                raise SourceError("PROVIDER_ACCESS_BLOCKED", status)
            if status == 404:
                raise SourceError("ARCHIVE_NOT_FOUND", status)
            if status != 200:
                raise SourceError("HTTP_ERROR", status)
            data = bytearray()
            if response.headers.get("Content-Encoding", "identity").lower() != "identity":
                raise SourceError("UNEXPECTED_CONTENT_ENCODING")
            for part in response.iter_bytes():
                if monotonic() > deadline:
                    raise SourceError("TRANSPORT_FAILURE")
                if len(data) + len(part) > limit:
                    raise SourceError("RESPONSE_LIMIT")
                data.extend(part)
            return bytes(data)
    except httpx.ProxyError as exc:
        # Keep proxy details out of logs. Only classify the CONNECT status.
        result = re.match(r"(\d{3})\b", str(exc))
        status = int(result[1]) if result else None
        raise SourceError("NETWORK_POLICY_BLOCKED" if status in {403, 407, 451}
                          else "TRANSPORT_FAILURE", status) from None
    except httpx.TransportError:
        raise SourceError("TRANSPORT_FAILURE") from None


def daily_url(day, market, kind):
    base = {"spot": "spot", "perpetual": "futures/um"}[market]
    folders = {"klines": "/1m", "aggTrades": ""}[kind]
    suffix = "1m" if kind == "klines" else "aggTrades"
    filename = f"XAUTUSDT-{suffix}-{day.isoformat()}"
    return f"https://data.binance.vision/data/{base}/daily/{kind}/XAUTUSDT{folders}/{filename}.zip", filename


def checked_decimals(fields):
    try:
        if any(not isinstance(field, str) or not re.fullmatch(r"[0-9]{1,32}(?:\.[0-9]{1,32})?", field)
               for field in fields):
            raise SourceError("PAYLOAD_INVALID")
        return tuple(map(Decimal, fields))
    except InvalidOperation:
        raise SourceError("PAYLOAD_INVALID") from None


def validate_archive(content, filename, day, market, kind, *, max_uncompressed, max_rows):
    unit = "us" if market == "spot" and day >= date(2025, 1, 1) else "ms"
    unit_ns = ns_timestamp(1, unit)
    seconds = int(datetime.combine(day, time(), timezone.utc).timestamp())
    start_ns = seconds * 1_000_000_000
    end_ns = start_ns + 86_400_000_000_000
    count = 0
    first = last = prev_key = None
    sides = {"BUY": 0, "SELL": 0}
    if kind == "klines":
        expected_columns = 12
        headers = {"open_time", "opentime"}
    else:
        expected_columns = 8 if market == "spot" else 7
        headers = {"agg_trade_id", "aggtradeid", "aggregate_trade_id"}
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            members = archive.infolist()
            if len(members) != 1 or members[0].filename != f"{filename}.csv":
                raise SourceError("PAYLOAD_INVALID")
            member = members[0]
            if member.file_size > max_uncompressed:
                raise SourceError("UNCOMPRESSED_LIMIT")
            with archive.open(member) as file:
                with io.TextIOWrapper(file, encoding="utf-8-sig", newline="") as reader:
                    for physical, row in enumerate(csv.reader(reader)):
                        if physical == 0 and row and row[0].lower() in headers:
                            if len(row) != expected_columns:
                                raise SourceError("PAYLOAD_INVALID")
                            continue
                        if len(row) != expected_columns or any(len(item) > 96 for item in row):
                            raise SourceError("PAYLOAD_INVALID")
                        if count == max_rows:
                            raise SourceError("ROW_LIMIT")
                        if kind == "klines":
                            key = int(row[0])
                            observed = ns_timestamp(key, unit)
                            close_ns = ns_timestamp(int(row[6]), unit)
                            opening, high, low, close, _ = checked_decimals(row[1:6])
                            if not (0 < low <= min(opening, close) <= max(opening, close) <= high):
                                raise SourceError("PAYLOAD_INVALID")
                            if int(row[8]) < 0 or observed % 60_000_000_000 or close_ns != observed + 60_000_000_000 - unit_ns:
                                raise SourceError("PAYLOAD_INVALID")
                        else:
                            key = int(row[0])
                            observed = ns_timestamp(int(row[5]), unit)
                            price, size = checked_decimals(row[1:3])
                            maker = row[6].lower()
                            if (price <= 0 or size <= 0 or maker not in {"true", "false"} or key < 0
                                    or not 0 <= int(row[3]) <= int(row[4])):
                                raise SourceError("PAYLOAD_INVALID")
                            sides["SELL" if maker == "true" else "BUY"] += 1
                        if not start_ns <= observed < end_ns:
                            raise SourceError("PAYLOAD_INVALID")
                        if prev_key is not None and key <= prev_key:
                            raise SourceError("DUPLICATE_OR_UNORDERED")
                        prev_key = key
                        first = observed if first is None else min(first, observed)
                        last = observed if last is None else max(last, observed)
                        count += 1
    except (ValueError, UnicodeError, zipfile.BadZipFile, csv.Error):
        raise SourceError("PAYLOAD_INVALID") from None
    if not count:
        raise SourceError("EMPTY")
    return {
        "records": count, "first_event_ns": first, "last_event_ns": last,
        "timestamp_unit": unit, "aggregated_trades": kind == "aggTrades",
        "taker_side_counts": sides if kind == "aggTrades" else None,
        "historical_receive_ts_ns": None, "historical_available_ts_ns": None,
    }


def fetch_daily(client, store, *, day, market, kind, instrument_key, code_revision,
                max_download, max_uncompressed, max_rows):
    if day >= datetime.now(timezone.utc).date() or not instrument_key:
        raise ValueError("A closed UTC date and resolved XAUT instrument key are required")
    url, filename = daily_url(day, market, kind)
    run_id = f"binance:{market}:{kind}:{day.isoformat()}"
    stored = list(store.iter_stream(run_id, "binance_archive", "https_daily"))
    if stored:
        if len(stored) != 1:
            raise ValueError("Expected one immutable object per archive run")
        _, envelope, zipped = stored[0]
        provenance = envelope["provenance"]
        if digest(zipped) != provenance["archive_sha256"] or envelope["instrument_key"] != instrument_key:
            raise ValueError("Stored archive provenance mismatch")
        return provenance
    checksum_bytes = get_public(client, url + ".CHECKSUM", 1024)
    expected_daily_digest(checksum_bytes, filename)
    zipped = get_public(client, url, max_download)
    return store_daily_bytes(store, zipped, checksum_bytes, day=day, market=market, kind=kind,
                             instrument_key=instrument_key, code_revision=code_revision,
                             max_uncompressed=max_uncompressed, max_rows=max_rows)


def expected_daily_digest(checksum_bytes, filename):
    expected = re.fullmatch(rb"([0-9a-fA-F]{64})[ \t]+\*?" + re.escape((filename + ".zip").encode())
                            + rb"\s*", checksum_bytes)
    if expected is None:
        raise SourceError("INVALID_CHECKSUM_MANIFEST")
    return expected[1].decode().lower()


def store_daily_bytes(store, zipped, checksum_bytes, *, day, market, kind, instrument_key, code_revision,
                      max_uncompressed, max_rows):
    if day >= datetime.now(timezone.utc).date() or not instrument_key:
        raise ValueError("A closed UTC date and resolved XAUT instrument key are required")
    url, filename = daily_url(day, market, kind)
    run_id = f"binance:{market}:{kind}:{day.isoformat()}"
    calculated = digest(zipped)
    if calculated != expected_daily_digest(checksum_bytes, filename):
        raise SourceError("CHECKSUM_MISMATCH")
    prior = list(store.iter_stream(run_id, "binance_archive", "https_daily"))
    if prior:
        if (len(prior) != 1 or prior[0][1]["instrument_key"] != instrument_key
                or digest(prior[0][2]) != calculated):
            raise ValueError("Stored archive provenance mismatch")
        return prior[0][1]["provenance"]
    summary = validate_archive(zipped, filename, day, market, kind,
                               max_uncompressed=max_uncompressed, max_rows=max_rows)
    provenance = {
        "url": url, "checksum_url": url + ".CHECKSUM", "archive_sha256": calculated,
        "checksum_manifest_sha256": digest(checksum_bytes), "trade_volume_unit": "unresolved",
        "utc_date": day.isoformat(), "schema_version": 1, **summary,
    }
    store.append([Record(run_id, "binance_archive", "https_daily", kind,
                         instrument_key, 0, time_ns(), zipped, {}, provenance)], code_revision=code_revision)
    return provenance
