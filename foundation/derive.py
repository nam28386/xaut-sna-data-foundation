"""Normalize public Derive v3 XAUT option metadata and ticker snapshots."""

from datetime import datetime, timezone
import re

from .derivatives import OPTION_VALUES, common, number, quote_quality, timestamp
from .raw import canonical_json, digest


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
    return {
        **common(raw_ref, envelope, publish=timestamp(native.get("t")),
                 quality=quote_quality(values, None, 0)),
        **values, "symbol": metadata["symbol"], "quote_age_ns": None,
        "reference": metadata["underlying_reference"], "native_quantity_unit": metadata["quantity_unit"],
        "greeks_model": None, "strike": metadata["strike"],
        "expiry_ts_ns": metadata["expiry_ts_ns"], "option_type": metadata["option_type"],
    }
