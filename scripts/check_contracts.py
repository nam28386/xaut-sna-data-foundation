"""Validate the version 1 source and family contracts."""

import json
from pathlib import Path
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parents[1]


def validate(families_contract, source_contract):
    capabilities = source_contract["capabilities"]
    capability_set = set(capabilities)
    if len(capabilities) != 24 or len(capability_set) != 24:
        raise ValueError("Hợp đồng phải có đúng 24 capability duy nhất.")

    families = families_contract["families"]
    expected_ids = {f"F{number:02}" for number in range(1, 19)}
    if len(families) != 18 or {family["id"] for family in families} != expected_ids:
        raise ValueError("Hợp đồng phải có đúng 18 ID duy nhất từ F01 đến F18.")
    for family in families:
        required = family["required_capabilities"]
        optional = family["optional_capabilities"]
        if not required or len(required + optional) != len(set(required + optional)):
            raise ValueError(f"{family['id']}: capability bắt buộc rỗng hoặc có tham chiếu trùng.")
        if unknown := set(required + optional) - capability_set:
            raise ValueError(f"{family['id']}: capability không có trong danh mục: {sorted(unknown)}")

    probes = source_contract["rest_probes"]
    ids = set()
    for probe in probes:
        if probe["id"] in ids or probe["capability"] not in capability_set:
            raise ValueError(f"{probe['id']}: mã REST trùng hoặc capability không hợp lệ.")
        ids.add(probe["id"])
        url = urlsplit(probe["url"])
        if url.scheme != "https" or not url.hostname or url.username or url.password:
            raise ValueError(f"{probe['id']}: địa chỉ REST phải là HTTPS công khai.")
    for group in ("stream_plans", "archive_plans"):
        entries = source_contract[group]
        if len({entry["id"] for entry in entries}) != len(entries):
            raise ValueError(f"{group}: có ID bị trùng.")
        for entry in entries:
            if unknown := set(entry["capabilities"]) - capability_set:
                raise ValueError(f"{entry['id']}: capability không có trong danh mục: {sorted(unknown)}")
    return len(families), len(capabilities), len(probes)


def main():
    families = json.loads((ROOT / "configs/families.json").read_text())
    sources = json.loads((ROOT / "configs/sources.json").read_text())
    family_count, capability_count, probe_count = validate(families, sources)
    print(f"PASS · {family_count} họ · {capability_count} capability · {probe_count} phép thử REST theo hợp đồng")


if __name__ == "__main__":
    main()
