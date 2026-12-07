"""Bounded remediation regression using the existing authorized archive and streams."""

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
from hashlib import file_digest
import json
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

import duckdb
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from foundation.alignment import BookAsOf
from foundation.coverage import ArtifactEvidence
from foundation.depth import write_depth
from foundation.derivatives import align_observed_option_book
from foundation.raw import RawStore
from scripts.audit_usdm_volume import archive_rows, checked_zip_rows
from foundation.reconciliation import execution_minute_audit


BASELINE = ROOT / "evidence/final-data-foundation-2026-12-07.json"
BUDGET = 1_073_741_824


def hash_file(path):
    with Path(path).open("rb") as data:
        return file_digest(data, "sha256").hexdigest()


def parquet_rows(paths):
    for path in paths:
        yield from pq.ParquetFile(path).read().to_pylist()


def footprint(root):
    return sum(p.stat().st_size for p in root.rglob("*") if p.is_file())


def sessions(manifest, old):
    for s in manifest["core_and_options_soak"]["sessions"]:
        if "depth@" in s["topic"] or s["topic"].startswith("orderbook."):
            yield s, 200
    for group in ("live_smoke", "soak"):
        s = next(s for s in old[group] if s["topic"] == "xautusdt@depth@100ms")
        yield {**s, "id": s["source"], "snapshot_artifact": s["snapshot_chunk"]}, 100


def replay_case(audit, session, stride, old_paths, output):
    conn = session["connection_id"]
    paths = defaultdict(list)
    for kind, candidates in old_paths.items():
        paths[kind] = [r for r in parquet_rows(candidates) if r["connection_id"] == conn]
    if "instrument_key" not in session:
        session = dict(session, instrument_key=paths["bbo"][0]["instrument_key"])
    key = session["instrument_key"]
    venue, market, symbol, _ = key.split(":")
    protocol = "bybit" if venue == "bybit" else "binance_spot" if market == "spot" else "binance_usdm"
    info = session.get("snapshot_artifact")
    def run():
        snapshot = ()
        if info is not None:
            ref = info["chunk"] + ":0"
            env, body = audit.raw(ref)
            snapshot = [(ref, env, body)]
        return write_depth(audit.raw_stream(session), snapshot, output, protocol=protocol, symbol=symbol,
                           instrument_key=key, market_type=market, stride=stride, max_rows=250_000)
    artifacts = run()
    if run() != artifacts:
        raise ValueError("Non-deterministic Parquet re-run")
    new = {kind: list(parquet_rows([path for path, _ in items])) for kind, items in artifacts.items()}
    same_counts = {}
    for kind, identity, fields in (
        ("bbo", ("raw_ref",), ("best_bid", "best_ask", "bid_size", "ask_size", "receive_ts_ns",
                               "input_ready_ts_ns", "event_ts_ns", "publish_ts_ns")),
        ("book_levels", ("raw_ref", "side", "level"), ("price", "quantity", "state_sha256")),
    ):
        baseline = {tuple(row[k] for k in identity): row for row in paths[kind]}
        normalized = {tuple(row[k] for k in identity): row for row in new[kind]}
        if baseline.keys() - normalized.keys() or (kind == "bbo" and baseline.keys() != normalized.keys()):
            raise ValueError(f"Unexpected change in historical {kind} identity")
        overlap = [normalized[key] for key in baseline]
        for row in overlap:
            prior = baseline[tuple(row[k] for k in identity)]
            if any(f in prior and prior[f] != row[f] for f in fields):
                raise ValueError(f"Unexpected change in {kind}")
        same_counts[kind] = len(overlap)
    with duckdb.connect(":memory:") as db:
        for kind, files in artifacts.items():
            actual = db.execute("SELECT count(*) FROM read_parquet(?)", [[str(path) for path, _ in files]]).fetchone()[0]
            if actual != len(new[kind]):
                raise ValueError("DuckDB count mismatch")
    if any(r["available_ts_ns"] is not None for r in new["bbo"]):
        raise ValueError("Feature availability imputed")
    return {
        "connection_id": conn, "protocol": protocol, "clock": "local_receive_utc_ns",
        "matching_previous_rows": same_counts, "rows": {k: len(v) for k, v in new.items()},
        "artifacts": {k: [{"path": str(path), "sha256": hash_file(path), "rows_sha256": checksum}
                          for path, checksum in items] for k, items in artifacts.items()},
        "recovering_intervals_with_open_end": sum(r["end_input_ready_ts_ns"] is None for r in new["quality_intervals"]),
        "feature_availability_known": 0,
    }, session


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=BASELINE)
    args = parser.parse_args()
    evidence = json.loads(args.manifest.read_text())
    previous = json.loads((ROOT / evidence["baseline_manifest_path"]).read_text())
    audit = ArtifactEvidence(evidence)
    used = footprint(audit.root)
    original = {path: hash_file(path) for path in audit.root.rglob("manifest.sqlite3")}
    run_id = f"remediation-v2-{uuid4().hex}"
    output = RawStore(audit.root / run_id, quota_root=audit.root, namespace="real", quota_bytes=BUDGET,
                      chunk_bytes=16 * 1024**2, permission_status="authorized",
                      retention_policy="current Cloud task only")
    old_paths = defaultdict(list)
    for x in evidence["artifacts"]:
        p = Path(x["path"])
        if p.suffix == ".parquet":
            kind, _, _ = audit.partition(p)
            if kind in {"bbo", "book_levels"}:
                old_paths[kind].append(p)
    results, option_books = [], []
    for s, stride in sessions(evidence, previous):
        result, s = replay_case(audit, s, stride, old_paths, output)
        results.append(result)
        if s["topic"].startswith("orderbook.25."):
            option_books.append(BookAsOf(audit.replay(s), instrument_key=s["instrument_key"]))

    option_rows = list(audit.rows_from(evidence["core_and_options_soak"]["option_quote_artifacts"]))
    options = Counter()
    for _, row in option_rows:
        clean = dict(row, book_raw_ref=None, matching_engine_book_ts_ns=None, observed_book_recency_ns=None)
        matches = [align_observed_option_book(clean, book) for book in option_books]
        attached = [match for match in matches if match["book_raw_ref"] is not None]
        if len(attached) > 1 or (attached[0] if attached else clean)["book_raw_ref"] != row["book_raw_ref"]:
            raise ValueError("Unexpected option book alignment change")
        options["ticker_rows"] += 1
        options["matched_book_rows"] += bool(attached)
        options["native_quote_age_rows"] += row["quote_age_ns"] is not None

    old_artifacts = {a["id"]: a for a in previous["artifacts"]}
    executions = Path(audit.artifacts["archive:perpetual:executions"]["path"])
    volume = execution_minute_audit(archive_rows(old_artifacts["archive:perpetual:klines"]),
                                   archive_rows(old_artifacts["archive:perpetual:aggTrades"]),
                                   checked_zip_rows(executions.read_bytes()))
    if any(volume[k] for k in ("execution_count_mismatches", "execution_volume_mismatches", "unlinked_execution_ids")):
        raise ValueError("Execution reconciliation regressed")
    if any(hash_file(path) != checksum for path, checksum in original.items()):
        raise ValueError("Previous SQLite evidence was modified")
    final_usage = footprint(audit.root)
    print(json.dumps({
        "run_id": run_id, "finished_utc": datetime.now(timezone.utc).isoformat(),
        "implementation_base": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "input_manifest_sha256": hash_file(args.manifest), "storage_bytes_before": used,
        "storage_bytes_after": final_usage, "budget_bytes": BUDGET, "previous_manifests_unchanged": True,
        "sessions": results, "options": dict(options),
        "usdm": {k: v for k, v in volume.items() if isinstance(v, int)},
        "usdm_discrepancy_statuses": [v["status"] for v in volume["aggregate_discrepancies"]],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
