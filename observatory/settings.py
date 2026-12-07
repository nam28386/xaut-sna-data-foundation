"""Operator-selected storage policy. Profiles carry paths and permissions, never secrets."""

from dataclasses import dataclass
from datetime import date, datetime, timezone
import json
from pathlib import Path
import tempfile

from foundation.local_paths import authorized_path
from foundation.raw import git_boundary

from .contracts import BUDGET

MIN_BUDGET=64*1024


@dataclass(frozen=True)
class Settings:
    root: Path
    output: Path
    quota_bytes: int
    authorized: bool
    retention: str

    @classmethod
    def load(cls, profile=None, *, root=None, output=None, quota=None, authorized=None, retention=None):
        spec={}
        if profile:
            profile=Path(profile).resolve(strict=True)
            spec=json.loads(profile.read_text(encoding="utf-8"))
            if not isinstance(spec,dict) or set(spec)-{"schema_version","data_root","output_dir","quota_bytes",
                                                       "storage_authorized","retention"} or spec.get("schema_version")!=1:
                raise ValueError("Profile không đúng schema v1.")
        stored=spec.get("data_root")
        if root is None and stored:
            root=Path(stored)
            if not root.is_absolute():
                root=profile.parent/root
        if root is None:
            raise ValueError("Cần --data-root hoặc --profile với root được cấp quyền.")
        root=Path(root).resolve(strict=True)
        if not root.is_dir() or any(git_boundary(p) for p in (root,*root.parents)):
            raise ValueError("Root dữ liệu phải là thư mục ngoài checkout.")
        output=authorized_path(root,output or spec.get("output_dir","observatory-runs"),file=False,exists=False)
        if output.exists() and not output.is_dir():
            raise ValueError("Output cần là thư mục.")
        quota=quota if quota is not None else spec.get("quota_bytes", BUDGET)
        if type(quota) is not int or not MIN_BUDGET<=quota<=BUDGET:
            raise ValueError("Quota phải nằm trong 64 KiB–1 GiB.")
        granted=authorized if authorized is not None else spec.get("storage_authorized",False)
        retention=retention or spec.get("retention","")
        if type(granted) is not bool or not isinstance(retention,str) or len(retention)>256 or not retention.strip():
            raise ValueError("Phải chọn chính sách lưu giữ rõ ràng trong profile.")
        return cls(root,output,quota,granted,retention.strip())

    def require_real(self):
        if not self.authorized:
            raise ValueError("Cần quyền lưu trữ thật rõ ràng từ người vận hành.")


def fixture_root(root=None):
    return Path(root).resolve() if root else Path(tempfile.mkdtemp(prefix="xaut-fixture-")).resolve()


def day_ns(value):
    day=date.fromisoformat(value) if isinstance(value,str) else value
    return int(datetime.combine(day,datetime.min.time(),tzinfo=timezone.utc).timestamp())*10**9
