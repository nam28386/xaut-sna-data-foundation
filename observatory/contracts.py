"""Versioned local contracts and the shared Arrow schemas."""

from functools import lru_cache
import json
from pathlib import Path

import pyarrow as pa

ROOT = Path(__file__).resolve().parents[1]
VERSION = "1.0.0"
MINUTE = 60_000_000_000
SECOND = 1_000_000_000
SCALES = {"M1": 1, "M5": 5, "M15": 15, "H1": 60}
REAL_ROOT = Path("/workspace/scratch/xaut-real-acceptance/store")
BUDGET = 1 << 30
STR = pa.string()
INT = pa.int64()
BOOL = pa.bool_()
TEXTS = pa.list_(STR)
VALUES = pa.map_(STR, pa.decimal128(38, 12))
ATTRIBUTES = pa.map_(STR, STR)
STAMPS = [
    ("event_ts_ns", INT), ("publish_ts_ns", INT), ("receive_ts_ns", INT), ("input_ready_ts_ns", INT),
    ("processing_ts_ns", INT), ("available_ts_ns", INT), ("replay_clock", STR), ("anchor_ns", INT),
]
IDENTITY = [("scope", STR), ("instrument_key", STR), ("venue", STR), ("session", STR)]
REFS = [("raw_refs", TEXTS), ("normalized_refs", TEXTS)]
SCHEMAS = {
    "measurements": pa.schema(IDENTITY + STAMPS + REFS + [
        ("group_id", STR), ("version", STR), ("scale", STR), ("quality", STR),
        ("values", VALUES), ("attributes", ATTRIBUTES),
    ]),
    "states": pa.schema(IDENTITY + STAMPS + REFS + [
        ("dimensions", ATTRIBUTES), ("values", VALUES), ("epoch", STR), ("scale", STR),
    ]),
    "evaluations": pa.schema(IDENTITY + STAMPS + [
        ("family_id", STR), ("status", STR), ("missing", TEXTS), ("reason", STR), ("scale", STR),
        ("eligible", BOOL), ("validation_status", STR),
    ]),
    "cases": pa.schema(IDENTITY + STAMPS + REFS + [
        ("case_id", STR), ("dataset", STR), ("code_version", STR), ("start_ns", INT),
        ("primary_family", STR), ("secondary_families", TEXTS), ("parent_case_id", STR),
        ("previous_case_id", STR), ("outcome_id", STR), ("scale", STR), ("phase", STR), ("premise", STR),
        ("supporting", TEXTS), ("contradicting", TEXTS), ("hypotheses", TEXTS), ("invalidation", STR),
        ("vsa_notes", STR), ("tricky", STR), ("unknowns", TEXTS), ("quality", STR), ("dimensions", ATTRIBUTES),
    ]),
    "case_past": pa.schema([
        ("case_id", STR), ("observed_ns", INT), ("values", VALUES), ("dimensions", ATTRIBUTES),
        ("epoch", STR),
    ] + REFS),
    "case_now": pa.schema([
        ("case_id", STR), ("observed_ns", INT), ("values", VALUES), ("status", STR),
    ] + REFS),
    "episodes": pa.schema(IDENTITY + [
        ("case_id", STR), ("observed_ns", INT), ("family_id", STR), ("scale", STR),
        ("phase", STR), ("reason", STR), ("end_ns", INT),
    ]),
    "outcome_path": pa.schema([
        ("outcome_id", STR), ("case_id", STR), ("observed_ns", INT), ("price", pa.decimal128(38, 12)),
        ("price_field", STR), ("epoch", STR),
    ] + REFS),
    "outcomes": pa.schema([
        ("outcome_id", STR), ("case_id", STR), ("scope", STR), ("observed_ns", INT),
        ("end_ns", INT), ("status", STR), ("values", VALUES),
    ] + REFS),
}


@lru_cache
def config():
    data = json.loads((ROOT / "configs/observatory-v1.json").read_text())
    registry = {entry["id"]: entry for entry in data["measurements"]}
    if set(registry) != {f"M{i:02}" for i in range(1, 13)}:
        raise ValueError("Invalid measurement contract")
    families = json.loads((ROOT / "configs/families.json").read_text())["families"]
    originals = {row["id"]: row for row in families}
    if originals.keys() != data["families"].keys():
        raise ValueError("Observation rules must retain all frozen family identities")
    data["measurements"] = registry
    data["family_contracts"] = originals
    return data
