"""Compute capability and family coverage from a bounded real-data acceptance manifest."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import sys


ROOT = Path(__file__).resolve().parents[1]
REPLAY_REQUIRED = {"bbo", "l2_snapshot", "l2_delta", "cross_venue_quotes", "option_l2", "historical_l2"}
SUPPORTED_CLOCKS = {"event_utc_ns", "local_receive_utc_ns"}


def listed_artifact(artifact):
    return (isinstance(artifact.get("path"), str)
            and re.fullmatch(r"[0-9a-f]{64}", artifact.get("sha256", "")) is not None
            and type(artifact.get("records")) is int and artifact["records"] > 0)


def verify_local_artifacts(evidence):
    """Validate local content and return observations derived from available artifacts."""
    sys.path.insert(0, str(ROOT))
    from foundation.coverage import verified_projection

    return verified_projection(evidence)


def is_accepted(observation, artifacts):
    refs = observation.get("artifact_refs", [])
    return (
        observation.get("real_sample_observed") is True
        and observation.get("record_count", 0) > 0
        and observation.get("raw_persisted") is True
        and observation.get("schema_normalized") is True
        and observation.get("integrity_verified") is True
        and bool(refs)
        and all(ref in artifacts and listed_artifact(artifacts[ref]) for ref in refs)
        and (observation["capability"] not in REPLAY_REQUIRED or observation.get("replay_verified") is True)
    )


def overlap_windows(required, coverage_by_scope):
    """Intersect half-open intervals only within a declared instrument scope and clock."""
    result = []
    for (scope, clock), group in sorted(coverage_by_scope.items()):
        if not set(required) <= group.keys():
            continue
        if all(last == first + 1 for capability in required for first, last in group[capability]):
            points = set.intersection(*({first for first, _ in group[capability]} for capability in required))
            shared = [(point, point + 1) for point in points]
        else:
            shared = group[required[0]]
            for capability in required[1:]:
                shared = [(max(a, c), min(b, d)) for a, b in shared for c, d in group[capability]
                          if max(a, c) < min(b, d)]
                if not shared:
                    break
        for first, last in sorted(set(shared)):
            result.append({"scope": scope, "clock": clock, "start_ns": first, "end_ns": last})
    return result


def snapshot(sources, families, evidence):
    observations = defaultdict(list)
    windows = defaultdict(lambda: defaultdict(list))
    artifacts = {record["id"]: record for record in evidence["artifacts"]}
    if len(artifacts) != len(evidence["artifacts"]):
        raise ValueError("Duplicate artifact identity")
    scope_registry = evidence.get("coverage_scopes")
    capabilities = sources["capabilities"]
    configured = {entry["capability"] for entry in sources["rest_probes"]} | {
        key for entry in sources["stream_plans"] + sources["archive_plans"] for key in entry["capabilities"]
    } | {"cross_venue_quotes"}
    for row in evidence["coverage_observations"]:
        capability = row["capability"]
        if capability not in capabilities:
            raise ValueError(f"Unknown capability: {capability}")
        accepted = is_accepted(row, artifacts)
        observations[capability].append({**row, "pipeline_accepted": accepted})
        if not accepted:
            continue
        for window in row.get("windows", []):
            first, last = window["start_ns"], window["end_ns"]
            if type(first) is not int or type(last) is not int or first >= last:
                raise ValueError(f"Invalid observation window for {capability}")
            if scope_registry is not None:
                scope = scope_registry.get(window["scope"])
                instruments = set(window.get("instrument_keys", []))
                if (not scope or window["clock"] not in SUPPORTED_CLOCKS
                        or window["clock"] != scope["clock"] or window.get("quality_verified") is not True
                        or not instruments or not instruments <= set(scope["instrument_keys"])):
                    raise ValueError(f"Window does not meet declared clock, instrument or quality scope: {capability}")
                if scope["mode"] == "sampled_anchor":
                    anchors = scope["anchor_timestamps_ns"]
                    if not anchors or any(type(point) is not int for point in anchors) or anchors != sorted(set(anchors)):
                        raise ValueError("Invalid ordered sample anchors")
                    series = windows[window["scope"], window["clock"]][capability]
                    series.extend((point, point + 1) for point in anchors if first <= point < last)
                    continue
            windows[window["scope"], window["clock"]][capability].append((first, last))

    reports = []
    accepted_ids = set()
    for capability in capabilities:
        observed = observations[capability]
        accepted = any(row["pipeline_accepted"] for row in observed)
        sampled = any(row.get("real_sample_observed") is True for row in observed)
        if accepted:
            accepted_ids.add(capability)
        reachable = [row["source_reachable"] for row in observed if row.get("source_reachable") is not None]
        reports.append({
            "capability": capability, "configured": capability in configured,
            "source_reachable": any(reachable) if reachable else None,
            "real_sample_observed": sampled, "pipeline_accepted": accepted,
            **{flag: any(row.get(flag) is True for row in observed) for flag in
               ("raw_persisted", "schema_normalized", "integrity_verified", "replay_verified")},
            "status": "ACCEPTED_SAMPLE" if accepted else "VERIFIED_SOURCE_SAMPLE" if sampled
                      else observed[-1].get("status", "PARTIAL") if observed else "NOT_RUN",
            "historical_coverage": [entry for row in observed for entry in row.get("historical_coverage", [])],
            "operational_coverage": [entry for row in observed for entry in row.get("operational_coverage", [])],
            "observations": observed,
        })

    family_reports = []
    for family in families["families"]:
        required = family["required_capabilities"]
        valid = overlap_windows(required, windows)
        point_samples = defaultdict(list)
        displayed = valid
        if scope_registry is not None:
            displayed = []
            for item in valid:
                if scope_registry[item["scope"]]["mode"] == "sampled_anchor":
                    point_samples[item["scope"]].append(item["start_ns"])
                else:
                    displayed.append(item)
            displayed.extend({"scope": scope, "clock": scope_registry[scope]["clock"], "mode": "sampled_anchor_span",
                              "start_ns": points[0], "end_ns": points[-1] + 1, "point_count": len(points)}
                             for scope, points in sorted(point_samples.items()))
        family_reports.append({
            "id": family["id"], "required_capabilities": required,
            "optional_capabilities": family["optional_capabilities"],
            "missing_accepted_capabilities": [capability for capability in required if capability not in accepted_ids],
            "observation_windows": displayed,
            **({"scope_quality": {scope: {key: value for key, value in scope_registry[scope].items()
                                          if key != "anchor_timestamps_ns"}
                                  for scope in sorted({w["scope"] for w in valid})},
                "point_in_time_anchors": len({point for points in point_samples.values() for point in points})}
               if scope_registry is not None else {}),
            "status": "OVERLAPPING_ACCEPTED_INPUTS" if valid else "PARTIAL",
            "interpretation_limit": family["interpretation_limit"], "frozen_caveat": family["caveat"],
        })
    return {
        "schema_version": 2, "time_basis": "UTC", "run_id": evidence["run_id"],
        "observed_at": evidence["finished_utc"],
        "sample_verified_capabilities": sum(row["real_sample_observed"] for row in reports),
        "pipeline_accepted_capabilities": len(accepted_ids),
        "families_with_overlapping_accepted_inputs": sum(bool(row["observation_windows"]) for row in family_reports),
        "capabilities": reports, "families": family_reports,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=ROOT / "evidence" / "real-data-acceptance-2026-12-07.json")
    parser.add_argument("--verify-local", action="store_true", help="Verify typed artifacts, raw lineage and observation support.")
    args = parser.parse_args()
    sources = json.loads((ROOT / "configs/sources.json").read_text())
    families = json.loads((ROOT / "configs/families.json").read_text())
    evidence = json.loads(args.manifest.read_text())
    if args.verify_local:
        evidence = verify_local_artifacts(evidence)
    report = snapshot(sources, families, evidence)
    report["reproduction_mode"] = ("ARTIFACT_VERIFIED_REPRODUCTION" if args.verify_local
                                   else "MANIFEST_ONLY_REPRODUCTION")
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
