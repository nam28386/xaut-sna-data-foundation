"""Generate the machine-readable coverage snapshot without promoting fixtures to live data."""

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]

# These are tested offline fields, not statements of real provider availability.
NORMALIZED_WITH_FIXTURE = {
    "instrument_meta", "bars", "trades", "signed_trades", "bbo", "l2_snapshot", "l2_delta",
    "mark_index", "funding", "liquidations", "option_meta", "option_chain", "option_quotes",
    "option_iv_greeks", "historical_bars", "historical_trades",
}
REPLAY_WITH_FIXTURE = {"bbo", "l2_snapshot", "l2_delta"}


def snapshot(sources, families, probe):
    attempts = probe["rest"] + probe["websocket"]
    if any(entry["outcome"] not in {"PROXY_BLOCKED", "PROXY_REJECTED", "SKIPPED_HOST_BLOCKED"}
           for entry in attempts):
        raise ValueError("Cập nhật đánh giá thực trước khi tái tạo ảnh chụp độ phủ.")
    configured = {
        capability for entry in sources["rest_probes"] for capability in [entry["capability"]]
    } | {
        capability for entry in sources["stream_plans"] + sources["archive_plans"]
        for capability in entry["capabilities"]
    } | {"cross_venue_quotes"}
    capabilities = []
    for capability in sources["capabilities"]:
        external = capability == "external_event_reference"
        normalized = capability in NORMALIZED_WITH_FIXTURE
        replay = capability in REPLAY_WITH_FIXTURE
        capabilities.append({
            "capability": capability, "configured": capability in configured,
            "source_reachable": None if external else False,
            "valid_instrument_discovered": False, "real_payload_observed": False,
            "schema_normalized": normalized, "schema_evidence": "synthetic_fixture" if normalized else None,
            "replay_integrity_verified": replay, "replay_evidence": "synthetic_fixture" if replay else None,
            "historical_coverage": [], "operational_coverage": [], "verified_market_data": False,
            "status": "NOT_RUN" if external else "BLOCKED",
            "evidence_refs": [] if external else ["E003–E006", "E012"],
        })
    report = []
    for family in families["families"]:
        required = family["required_capabilities"]
        report.append({
            "id": family["id"], "required_capabilities": required, "optional_capabilities": family["optional_capabilities"],
            "verified_market_data_capabilities": [], "missing_capabilities": required,
            "observation_windows": [], "data_quality": "UNOBSERVED", "status": "BLOCKED",
            "interpretation_limit": family["interpretation_limit"], "frozen_caveat": family["caveat"],
        })
    return {
        "schema_version": 1, "time_basis": "UTC", "observed_at": probe["finished_utc"],
        "real_data_capabilities_verified": 0, "families_with_overlapping_real_inputs": 0,
        "capabilities": capabilities, "families": report,
    }


def main():
    sources = json.loads((ROOT / "configs/sources.json").read_text())
    families = json.loads((ROOT / "configs/families.json").read_text())
    probe = json.loads((ROOT / "evidence/real-integration-connectivity.json").read_text())
    report = snapshot(sources, families, probe)
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
