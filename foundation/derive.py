"""Normalize public Derive v3 XAUT option metadata and ticker snapshots."""

from datetime import datetime, timezone
import json
import re
from time import time_ns
from uuid import uuid4

import httpx

from .archive import SourceError
from .derivatives import OPTION_VALUES, common, number, quote_observations, quote_quality, timestamp
from .raw import Record, canonical_json, digest


def option_instrument(native, raw_ref, envelope):
    symbol = native.get("instrument_name")
    if native.get("base_currency") != "XAUT" or native.get("instrument_type") != "option":
        return None
    match = re.fullmatch(r"XAUT-([0-9]{8})-([0-9]+(?:\.[0-9]+)?)-(C|P)", symbol or "")
    details = native.get("option_details")
    if not match or not isinstance(details, dict) or details.get("option_type") != match[3]:
        raise ValueError("Invalid Derive option identity")
    strike = number(details.get("strike"))
    expiry_seconds = details.get("expiry")
    if strike != number(match[2]) or type(expiry_seconds) is not int or expiry_seconds <= 0:
        raise ValueError("Invalid Derive option metadata")
    if datetime.fromtimestamp(expiry_seconds, timezone.utc).strftime("%Y%m%d") != match[1]:
        raise ValueError("Derive option expiry differs from its instrument name")
    version = digest(canonical_json(native))
    key = f"derive:option:{symbol}:{version}"
    return {
        **common(raw_ref, envelope, quality="METADATA_UNIT_UNKNOWN"),
        "instrument_key": key, "venue": "derive", "market_type": "option", "symbol": symbol,
        "base": "XAUT", "quote": native.get("quote_currency"), "settle": None,
        "metadata_sha256": version, "quantity_unit": None, "contract_multiplier": None,
        "tick_size": number(native.get("tick_size")), "lot_step": number(native.get("amount_step")),
        "strike": strike, "expiry_ts_ns": expiry_seconds * 1_000_000_000,
        "option_type": {"C": "CALL", "P": "PUT"}[match[3]],
        "underlying_reference": details.get("index"), "native_status": "ACTIVE" if native.get("is_active") else "INACTIVE",
        "effective_from_ns": None,
    }


def option_ticker(native, raw_ref, envelope, metadata):
    if metadata["venue"] != "derive" or envelope["instrument_key"] != metadata["instrument_key"]:
        raise ValueError("Derive ticker requires matching observed option metadata")
    pricing = native.get("option_pricing") or {}
    stats = native.get("stats") or {}
    values = dict.fromkeys(OPTION_VALUES)
    values.update({
        "bid_price": number(native.get("b")), "ask_price": number(native.get("a")),
        "bid_size": number(native.get("B")), "ask_size": number(native.get("A")),
        "bid_iv": number(pricing.get("bi")), "ask_iv": number(pricing.get("ai")),
        "mark_iv": number(pricing.get("i")), "mark_price": number(native.get("M")),
        "underlying_price": number(native.get("I")), "delta": number(pricing.get("d")),
        "gamma": number(pricing.get("g")), "vega": number(pricing.get("v")),
        "theta": number(pricing.get("t")), "open_interest": number(stats.get("oi")),
        "volume": number(stats.get("c")),
    })
    published = timestamp(native.get("t"))
    return {
        **common(raw_ref, envelope, publish=published,
                 quality=quote_quality(values, None, 0)),
        **values, "symbol": metadata["symbol"],
        **quote_observations(values, native_quote=None, published=published,
                             received=envelope["local_receive_ts_ns"]),
        "reference": metadata["underlying_reference"], "native_quantity_unit": metadata["quantity_unit"],
        "greeks_model": None, "strike": metadata["strike"],
        "expiry_ts_ns": metadata["expiry_ts_ns"], "option_type": metadata["option_type"],
    }


def sample_option(client, store, *, symbol, code_revision):
    """Acquire one identified public option and write instrument and ticker Parquet."""
    from .derivatives import SCHEMAS
    from .replay import write_partitions

    if not re.fullmatch(r"XAUT-[0-9]{8}-[0-9]+(?:\.[0-9]+)?-[CP]", symbol):
        raise ValueError("An exact Derive XAUT option symbol is required")
    run_id = uuid4().hex
    results = {}
    metadata = None
    for method in ("get_instrument", "get_ticker"):
        url = f"https://api.derive.xyz/v3/public/{method}"
        params = {"instrument_name": symbol}
        try:
            with client.stream("POST", url, json=params, follow_redirects=False, timeout=10) as response:
                if response.status_code != 200:
                    raise SourceError("HTTP_ERROR", response.status_code)
                body = bytearray()
                for chunk in response.iter_bytes():
                    if len(body) + len(chunk) > min(1_000_000, store.chunk_bytes // 2):
                        raise SourceError("RESPONSE_LIMIT")
                    body.extend(chunk)
        except httpx.ProxyError:
            raise SourceError("NETWORK_POLICY_OR_PROXY_FAILURE") from None
        except httpx.TransportError:
            raise SourceError("TRANSPORT_FAILURE") from None
        record = Record(run_id, f"derive_{method}", "https", "rest_json",
                        None if metadata is None else metadata["instrument_key"], 0, time_ns(),
                        bytes(body), {}, {"endpoint": url, "params": params})
        ref = store.append([record], code_revision=code_revision) + ":0"
        payload = json.loads(body)
        if payload.get("error") or not isinstance(payload.get("result"), dict):
            raise SourceError("DERIVE_API_ERROR")
        native = payload["result"]
        if metadata is None:
            metadata = option_instrument(native, ref, record.as_envelope())
            if metadata is None or metadata["symbol"] != symbol:
                raise SourceError("INSTRUMENT_IDENTITY_MISMATCH")
            table, row = "instruments", metadata
        else:
            table, row = "option_chain", option_ticker(native, ref, record.as_envelope(), metadata)
        results[table] = {
            "raw_ref": ref,
            "partitions": write_partitions([row], SCHEMAS[table], store.root.parent / "normalized" / table,
                                           venue="derive", market_type="option", max_rows=1,
                                           max_bytes=store.quota_bytes, store=store),
        }
    return {"run_id": run_id, "instrument_key": metadata["instrument_key"], "tables": results}
