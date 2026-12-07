"""Discover typed outputs from Foundation and register immutable dataset versions."""

from hashlib import file_digest, sha256
import json
from pathlib import Path
import re
import sqlite3

import pyarrow.parquet as pq

from foundation.coverage import ArtifactEvidence, SCHEMAS, verify_digest
from foundation.local_paths import authorized_path
from foundation.raw import RawStore, canonical_json

from .contracts import ROOT

DATASET_VERSION=1
KINDS={"instruments","historical/bars","historical/trades","trades","bbo","book_updates","option_book_updates",
       "book_checkpoints","book_levels","quality_intervals","futures_state","option_chain","option_trades",
       "live/bars","live/spot_rest_bbo","live/bar_tape_comparisons"}
ID=re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,78}\Z")


def digest_file(path):
    with path.open("rb") as source:
        return file_digest(source,"sha256").hexdigest()


def dataset_dir(settings):
    return authorized_path(settings.root,"datasets",file=False,exists=False)


def datasets(settings):
    path=dataset_dir(settings)
    if not path.exists():
        return []
    return sorted(f.stem for f in path.glob("*.json") if f.is_file() and not f.is_symlink())


def catalog(settings):
    raw={}
    for manifest in sorted(settings.root.rglob("manifest.sqlite3")):
        db=authorized_path(settings.root,manifest,recorded_root=settings.root)
        if db.parent.name!="real":
            continue
        with sqlite3.connect(db.as_uri()+"?mode=ro",uri=True) as connection:
            for h,name,count in connection.execute(
                    "SELECT sha256,path,records FROM chunks WHERE permission_status='authorized' ORDER BY sha256"):
                if not re.fullmatch(r"[0-9a-f]{64}",h) or name!=f"{h}.jsonl.gz" or count<=0:
                    raise ValueError("Raw catalog không hợp lệ.")
                file=authorized_path(settings.root,db.parent/"raw"/name,recorded_root=settings.root)
                raw.setdefault(h,{"path":file.relative_to(settings.root).as_posix(),"envelopes":count})
    return raw


def artifact_paths(root,subdirs):
    seen=set()
    for part in subdirs or (".",):
        base=root if part=="." else authorized_path(root,part,file=False)
        if not base.is_dir():
            raise ValueError("Phạm vi nhập phải là thư mục.")
        for p in sorted(base.rglob("*.parquet")):
            path=authorized_path(root,p,recorded_root=root)
            parts=path.relative_to(root).parts
            if "normalized" not in parts or "real" not in parts:
                continue
            i=parts.index("normalized")+1
            j=next((j for j in range(i,len(parts)) if parts[j].startswith("venue=")),i)
            if "/".join(parts[i:j]) in KINDS and path not in seen:
                seen.add(path)
                yield path


def _register(settings,name,payload):
    settings.require_real()
    if not ID.fullmatch(name):
        raise ValueError("Tên dataset dùng ký tự a–z, số, dấu chấm, gạch ngang hoặc gạch dưới.")
    directory=dataset_dir(settings)
    descriptor=directory/f"{name}.json"
    data=canonical_json({"schema_version":DATASET_VERSION,"dataset":name,**payload})
    if descriptor.exists():
        if descriptor.is_symlink() or descriptor.read_bytes()!=data:
            raise ValueError("Phiên bản dataset bất biến; hãy chọn tên mới.")
        return descriptor
    ctl=RawStore(settings.root/"inventory-control",namespace="real",quota_root=settings.root,
                 quota_bytes=settings.quota_bytes,chunk_bytes=65536,permission_status="authorized",
                 retention_policy=settings.retention)
    # Registry under the same quota, with the same atomic publish protocol.
    staging=ctl.root.parent/"normalized"/"datasets"/descriptor.name
    staging.parent.mkdir(parents=True,exist_ok=True)
    ctl.publish_normalized(staging,data)
    from foundation.raw import sync_directory
    import os
    with ctl.writer():
        directory.mkdir(exist_ok=True)
        try:
            os.link(staging,descriptor)
        except FileExistsError:
            if descriptor.is_symlink() or descriptor.read_bytes()!=data:
                raise ValueError("Phiên bản dataset vừa được đăng ký với nội dung khác.") from None
        sync_directory(directory)
    return descriptor


def register_scan(settings,name,*,subdirs=(),tape="aggregate"):
    settings.require_real()
    if tape not in {"aggregate","individual","as_reported"}:
        raise ValueError("Chọn một kiểu tape lịch sử.")
    raw=catalog(settings)
    artifacts=[]
    for path in artifact_paths(settings.root,subdirs):
        count=pq.ParquetFile(path).metadata.num_rows
        if count:
            h=digest_file(path)
            artifacts.append({"id":"parquet:"+path.relative_to(settings.root).as_posix(),
                              "path":path.relative_to(settings.root).as_posix(),"sha256":h,"records":count})
    if not artifacts or not raw:
        raise ValueError("Kho chưa có cả catalog raw và artifacts đã chuẩn hóa.")
    descriptor={"type":"foundation-catalog","artifacts":artifacts,"raw_index":raw,"archive_tape":tape}
    return _register(settings,name,descriptor)


def import_frozen(settings,name,manifest,*,expected_sha,tape="aggregate"):
    settings.require_real()
    if tape not in {"aggregate","individual","as_reported"}:
        raise ValueError("Chọn đúng một tape.")
    source=Path(manifest).resolve(strict=True)
    if not re.fullmatch("[a-f0-9]{64}",expected_sha):
        raise ValueError("Cần SHA-256 của manifest gốc.")
    verify_digest(source,expected_sha)
    value=json.loads(source.read_text(encoding="utf-8"))
    # Store original bytes as a named local artifact, never rewrite its paths.
    ctl=RawStore(settings.root/"inventory-control",namespace="real",quota_root=settings.root,
                 quota_bytes=settings.quota_bytes,chunk_bytes=65536,permission_status="authorized",
                 retention_policy=settings.retention)
    target=ctl.root.parent/"normalized"/"imports"/f"{expected_sha}.json"
    target.parent.mkdir(parents=True,exist_ok=True)
    ArtifactEvidence(value,root=settings.root)
    ctl.publish_normalized(target,source.read_bytes())
    return _register(settings,name,{"type":"foundation-frozen","manifest":target.relative_to(settings.root).as_posix(),
                                    "sha256":expected_sha,"archive_tape":tape})


def open_dataset(settings,name):
    settings.require_real()
    if not ID.fullmatch(name):
        raise ValueError("Dataset ID không hợp lệ.")
    p=authorized_path(settings.root,f"datasets/{name}.json")
    spec=json.loads(p.read_text(encoding="utf-8"))
    if spec.get("schema_version")!=DATASET_VERSION or spec.get("dataset")!=name:
        raise ValueError("Sai version hoặc danh tính dataset.")
    if spec.get("type")=="foundation-frozen":
        frozen=authorized_path(settings.root,spec["manifest"])
        verify_digest(frozen,spec["sha256"])
        evidence=json.loads(frozen.read_text(encoding="utf-8"))
        audit=ArtifactEvidence(evidence,root=settings.root)
    elif spec.get("type")=="foundation-catalog":
        index=spec["raw_index"]
        audit=ArtifactEvidence({"storage":{"root":str(settings.root)},"artifacts":spec["artifacts"]},
                               root=settings.root,local_index=index)
    else:
        raise ValueError("Dataset type không được hỗ trợ.")
    return spec,audit,digest_file(p)
