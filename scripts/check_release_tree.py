"""Fast release hygiene scan. Reports file names only, never token candidates."""

from pathlib import Path
import re
import subprocess


BLOCKED_SUFFIXES={".parquet",".arrow",".feather",".db",".duckdb",".sqlite",".sqlite3",".wal",".journal",
                  ".csv",".jsonl",".zip",".gz",".dbn",".pem",".key",".zst"}
PATTERNS=[
    re.compile(rb"\bgh[pousr]_[A-Za-z0-9]{25,}\b"),
    re.compile(rb"\bgithub_pat_[A-Za-z0-9_]{40,}\b"),
    re.compile(rb"-----BEGIN (?:RSA |EC |OPENSSH |DSA |ENCRYPTED )?PRIVATE KEY-----"),
    re.compile(rb"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"),
    re.compile(rb"https?://[^\s/]+:[^\s/@]+@[^\s/]+"),
    re.compile(rb"https?://[^\s]+[?&](?:X-Amz-Signature|X-Goog-Signature|Signature)=[A-Za-z0-9%+/]{24,}",re.I),
]
REQUIRED={"README.md","AGENTS.md","GOAL.md","uv.lock","observatory/static/app.js","observatory/__main__.py",
          "setup.sh","start.sh","setup.ps1","start.ps1","configs/observatory-profile.example.json",
          "tests/test_release_candidate.py","docs/INSTALLATION.md","docs/DATA_BOOTSTRAP.md","docs/TROUBLESHOOTING.md",
          "docs/OPERATIONS.md","docs/RELEASE_CHECKLIST.md","prompts/INDEPENDENT_RELEASE_REVIEW.md",
          ".github/ci-templates/offline.yml"}


def main():
    tracked=set(subprocess.check_output(["git","ls-files","-z"],text=True).strip("\0").split("\0"))
    errors=[]
    for name in sorted(REQUIRED-tracked):
        errors.append(("missing",name))
    for name in sorted(tracked):
        path=Path(name)
        if (path.suffix.lower() in BLOCKED_SUFFIXES or
                (path.name.startswith(".env") and path.name!=".env.example") or path.is_symlink()):
            errors.append(("blocked artifact",name))
            continue
        body=path.read_bytes()
        if b"\x00" in body and not (name.startswith("docs/images/") and path.suffix==".png"):
            errors.append(("unexpected binary",name))
        elif any(rule.search(body) for rule in PATTERNS):
            errors.append(("credential pattern",name))
    if errors:
        for reason,name in errors:
            print(reason, name)
        return 1
    print(f"PASS · {len(tracked)} tệp · kiểm tra mẫu credential và loại artifact bị cấm")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
