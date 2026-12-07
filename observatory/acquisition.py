"""Explicitly authorized bounded acquisition and local archive import."""

from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
import re
import subprocess
from time import time_ns

import httpx

from foundation.archive import SourceError, daily_url, fetch_daily, store_daily_bytes
from foundation.coverage import instrument_parts
from foundation.historical import ARCHIVE_TRADE_SCHEMA, normalize_daily
from foundation.imported_trades import imported_trades
from foundation.local_paths import authorized_path
from foundation.raw import RawStore, Record
from foundation.replay import write_partitions

from .contracts import ROOT
from .datasets import artifact_paths

ARCHIVE_MAX=8*1024**2
MIB=1024**2


def revision():
    return subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()


def storage_bytes(root):
    seen=set()
    total=0
    for path in root.rglob("*"):
        if path.is_symlink():
            raise ValueError("Kho chứa symbolic link.")
        if path.is_file():
            info=path.stat()
            identity=(info.st_dev,info.st_ino)
            if identity not in seen:
                seen.add(identity)
                total+=info.st_size
    return total


def open_store(settings,namespace):
    settings.require_real()
    base=settings.root if namespace=="." else authorized_path(settings.root,namespace,file=False,exists=False)
    return RawStore(base,namespace="real",quota_root=settings.root,quota_bytes=settings.quota_bytes,
                    chunk_bytes=min(settings.quota_bytes,16*MIB),permission_status="authorized",retention_policy=settings.retention)


def bootstrap_plan(settings,day,days,market,daily_estimate):
    if not 1<=days<=30 or not 1<=daily_estimate<=1024:
        raise ValueError("Chọn từ 1 đến 30 ngày và mức dự trù hợp lệ.")
    end=day+timedelta(days=days-1)
    if end>=datetime.now(timezone.utc).date():
        raise ValueError("Chỉ dùng ngày UTC đã kết thúc.")
    used=storage_bytes(settings.root)
    needed=days*daily_estimate*MIB
    return {"market":market,"start":day.isoformat(),"end":end.isoformat(),"days":days,
            "types":["klines","aggTrades"],"requests_at_most":days*4,"estimate_bytes":needed,
            "used_bytes":used,"quota_bytes":settings.quota_bytes,"fits":used+needed<=settings.quota_bytes,
            "availability":"UNVERIFIED_UNTIL_PROVIDER_RESPONSE"}


def bootstrap(settings,*,namespace,plan,instrument,provider_authorized,stop_after):
    settings.require_real()
    if not provider_authorized or not plan["fits"]:
        raise ValueError("Cần quyền nhà cung cấp và ngân sách dự trù đủ.")
    if not 1<=stop_after<=30:
        raise ValueError("Giới hạn dừng phải thuộc 1–30 ngày.")
    venue,market,symbol=instrument_parts(instrument)
    if (venue,market,symbol)!=("binance",plan["market"],"XAUTUSDT"):
        raise ValueError("Instrument không khớp nguồn bootstrap.")
    store=open_store(settings,namespace)
    ensure_metadata(settings,instrument)
    start=date.fromisoformat(plan["start"])
    results=[]
    with httpx.Client(follow_redirects=False) as client:
        for offset in range(min(stop_after,plan["days"])):
            day=start+timedelta(days=offset)
            report={"utc_day":day.isoformat(),"archives":{}}
            results.append(report)
            for kind in plan["types"]:
                try:
                    fetch_daily(client,store,day=day,market=market,kind=kind,instrument_key=instrument,
                                code_revision=revision(),max_download=ARCHIVE_MAX,max_uncompressed=64_000_000,max_rows=750_000)
                    partitions=normalize_daily(store,day=day,market=market,kind=kind,instrument_key=instrument,
                                               max_rows=750_000,quantity_unit="XAUT")
                    report["archives"][kind]={"state":"VERIFIED_INPUT","partitions":len(partitions)}
                except SourceError as exc:
                    report["archives"][kind]={"state":exc.state}
                    if exc.state not in {"ARCHIVE_NOT_FOUND"}:
                        return {"plan":plan,"results":results,"stop_reason":exc.state}
    return {"plan":plan,"results":results,"stop_reason":"BOUND_COMPLETE"}


def ensure_metadata(settings,instrument):
    from observatory.datasets import catalog
    from foundation.coverage import ArtifactEvidence
    from pyarrow.parquet import ParquetFile
    entries=[]
    for path in artifact_paths(settings.root,()):
        if "/instruments/" in path.as_posix() and ParquetFile(path).metadata.num_rows:
            entries.append({"id":path.relative_to(settings.root).as_posix(),"path":path.relative_to(settings.root).as_posix(),
                            "records":ParquetFile(path).metadata.num_rows,"sha256":sha256(path.read_bytes()).hexdigest()})
    audit=ArtifactEvidence({"storage":{"root":str(settings.root)},"artifacts":entries},local_index=catalog(settings))
    if instrument not in audit.metadata:
        raise ValueError("Thiếu metadata instrument đã xác minh. Chạy discovery Foundation hoặc nhập catalog tương thích.")


def bounded_file(settings,ref,limit):
    source=authorized_path(settings.root,ref)
    with source.open("rb") as f:
        data=f.read(limit+1)
    if len(data)>limit:
        raise ValueError("Tệp vượt giới hạn kích thước.")
    return source,data


def import_archive(settings,*,namespace,archive_type,day,instrument,path,checksum_file,expected_sha,provider_authorized):
    settings.require_real()
    if not provider_authorized or day>=datetime.now(timezone.utc).date():
        raise ValueError("Cần quyền sử dụng nguồn và ngày UTC đã hoàn tất.")
    venue,market,symbol=instrument_parts(instrument)
    if symbol!="XAUTUSDT":
        raise ValueError("Archive phải thuộc đúng XAUTUSDT.")
    src,payload=bounded_file(settings,path,ARCHIVE_MAX)
    _,checksum=bounded_file(settings,checksum_file,1024) if checksum_file else (None,None)
    if checksum:
        match=re.fullmatch(rb"([0-9a-fA-F]{64})[ \t]+\*?"+re.escape(src.name.encode())+rb"\s*",checksum)
        if not match:
            raise ValueError("CHECKSUM không ràng buộc đúng tên tệp.")
        expected_sha=match[1].decode().lower()
    if not expected_sha or sha256(payload).hexdigest()!=expected_sha.lower():
        raise ValueError("Checksum archive không khớp.")
    ensure_metadata(settings,instrument)
    store=open_store(settings,namespace)
    if archive_type in {"klines","aggTrades"}:
        if venue!="binance" or checksum is None or src.name!=daily_url(day,market,archive_type)[1]+".zip":
            raise ValueError("Binance yêu cầu ZIP đúng ngày và CHECKSUM nhà cung cấp.")
        summary=store_daily_bytes(store,payload,checksum,day=day,market=market,kind=archive_type,
                                  instrument_key=instrument,code_revision=revision(),max_uncompressed=64_000_000,max_rows=750_000)
        partitions=normalize_daily(store,day=day,market=market,kind=archive_type,instrument_key=instrument,
                                   max_rows=750_000,quantity_unit="XAUT")
        return {"state":"VERIFIED_INPUT","records":summary["records"],"partitions":len(partitions)}
    expected=("bybit","perpetual",f"XAUTUSDT{day}.csv.gz") if archive_type=="bybit-trades" else (
        "binance","perpetual",f"XAUTUSDT-trades-{day}.zip")
    if (venue,market,src.name)!=expected or (venue=="binance" and checksum is None):
        raise ValueError("Tape sai nguồn, ngày hoặc thiếu CHECKSUM Binance.")
    h=sha256(payload).hexdigest()
    parsed=list(imported_trades(payload,archive_type=archive_type,day=day,instrument_key=instrument,
                                raw_ref="",expected_sha=h))
    provider="binance_archive_execution" if venue=="binance" else "bybit_archive_trade_import"
    run=f"{provider}:{day}:{instrument}"
    prior=list(store.iter_stream(run,provider,"local_import"))
    if prior:
        ref,env,_=prior[0]
        if len(prior)!=1 or env["provenance"]["archive_sha256"]!=h:
            raise ValueError("Import tape hiện có không trùng checksum.")
    else:
        record=Record(run,provider,"local_import","trade_archive",instrument,0,time_ns(),payload,{},
                      {"archive_sha256":h,"utc_date":day.isoformat(),"records":len(parsed),
                       "checksum_provenance":"provider_file" if checksum and venue=="binance" else "operator_digest"})
        ref=store.append([record],code_revision=revision())+":0"
    records=({**r,"raw_ref":ref} for r in parsed)
    partitions=write_partitions(records,ARCHIVE_TRADE_SCHEMA,store.root.parent/"normalized"/"historical"/"trades",
                                venue=venue,market_type=market,max_rows=750_000,max_bytes=store.quota_bytes,
                                partition_clock="event_ts_ns",store=store)
    return {"state":"VERIFIED_INPUT","records":len(parsed),"partitions":len(partitions),
            "checksum_provenance":"provider_file" if checksum and venue=="binance" else "operator_digest"}
