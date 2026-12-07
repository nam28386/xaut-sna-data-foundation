"""Cross-check Binance USD-M native candles, aggTrades and individual executions."""

import argparse
import csv
import gzip
import hashlib
import io
import json
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from foundation.raw import payload_of
from foundation.reconciliation import execution_minute_audit


def checked_zip_rows(payload):
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        members = archive.infolist()
        if len(members) != 1 or members[0].file_size > 40 * 1024**2:
            raise ValueError("Unexpected archive layout or size")
        with archive.open(members[0]) as stream:
            return list(csv.DictReader(io.TextIOWrapper(stream, encoding="utf-8-sig")))


def archive_rows(artifact):
    blob = Path(artifact["path"]).read_bytes()
    if hashlib.sha256(blob).hexdigest() != artifact["sha256"]:
        raise ValueError("Raw container checksum mismatch")
    payload = payload_of(json.loads(gzip.decompress(blob)))
    if hashlib.sha256(payload).hexdigest() != artifact["original_archive_sha256"]:
        raise ValueError("Archive checksum mismatch")
    return checked_zip_rows(payload)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=ROOT / "evidence" / "real-data-acceptance-2026-12-07.json")
    parser.add_argument("--executions", type=Path, required=True)
    args = parser.parse_args()
    evidence = json.loads(args.manifest.read_text())
    artifacts = {artifact["id"]: artifact for artifact in evidence["artifacts"]}
    if args.executions.stat().st_size > 16 * 1024**2:
        raise ValueError("Execution archive exceeds size limit")
    raw = args.executions.read_bytes()
    checksum, filename = args.executions.with_name(args.executions.name + ".CHECKSUM").read_text().split()
    if filename.lstrip("*") != args.executions.name or hashlib.sha256(raw).hexdigest() != checksum.lower():
        raise ValueError("Provider individual-executions checksum mismatch")
    report = execution_minute_audit(archive_rows(artifacts["archive:perpetual:klines"]),
                                    archive_rows(artifacts["archive:perpetual:aggTrades"]),
                                    checked_zip_rows(raw))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
