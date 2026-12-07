"""Portable operator CLI, reusing Foundation V2 acquisition and storage."""

import argparse
from datetime import date
from decimal import InvalidOperation
import gzip
import json
from pathlib import Path
import platform
import sqlite3
import subprocess
import sys
from time import time_ns

import httpx

from foundation.archive import SourceError
from foundation.storage_platform import require_storage_platform

from .acquisition import (bootstrap, bootstrap_plan, bounded_file, ensure_metadata, import_archive,
                          open_store, storage_bytes)
from .contracts import MINUTE, config
from .data import real_data, synthetic_data
from .datasets import datasets, import_frozen, register_scan
from .settings import Settings, day_ns
from .store import Library, build


def settings_flags(cmd):
    cmd.add_argument("--profile",type=Path)
    cmd.add_argument("--data-root",type=Path)
    cmd.add_argument("--output-dir",help="Đường dẫn tương đối trong root dữ liệu.")
    cmd.add_argument("--quota-mib",type=int)
    cmd.add_argument("--storage-authorized",action="store_true",default=None)
    cmd.add_argument("--retention")


def policy(args):
    return Settings.load(args.profile,root=args.data_root,output=args.output_dir,
                         quota=args.quota_mib*1024**2 if args.quota_mib is not None else None,
                         authorized=args.storage_authorized,retention=args.retention)


def emit(result):
    print(json.dumps(result,ensure_ascii=False,indent=2))


def parser():
    p=argparse.ArgumentParser(description="XAUT SNA Observatory · quan sát offline và thu dữ liệu hữu hạn")
    action=p.add_subparsers(dest="command",required=True)
    for name,label in (("inventory","Danh mục dataset và phạm vi"),("demo","Build mẫu tổng hợp hoặc dataset đã nhập"),
                       ("build","Đo lường và tạo case"),("replay","Replay theo ngày hoặc cửa sổ UTC")):
        cmd=action.add_parser(name,help=label)
        settings_flags(cmd)
        cmd.add_argument("--dataset")
        cmd.add_argument("--fixture",action="store_true")
        cmd.add_argument("--scope")
        cmd.add_argument("--root",type=Path,help="Thư mục output fixture.")
        cmd.add_argument("--venue",choices=("binance","bybit","derive"))
        cmd.add_argument("--instrument")
        cmd.add_argument("--start-ns",type=int)
        cmd.add_argument("--end-ns",type=int)
        cmd.add_argument("--from-utc",type=date.fromisoformat)
        cmd.add_argument("--through-utc",type=date.fromisoformat)
    cmd=action.add_parser("doctor",help="Kiểm platform, quyền và dung lượng kho.")
    settings_flags(cmd)
    cmd.add_argument("--projected-hours",type=int,default=24)
    cmd.add_argument("--measured-mib-per-hour",type=int)
    cmd=action.add_parser("dataset-index",help="Đăng ký version từ raw catalog và Parquet Foundation.")
    settings_flags(cmd)
    cmd.add_argument("--name",required=True)
    cmd.add_argument("--include",action="append",default=[],help="Thư mục con cần index, có thể lặp.")
    cmd.add_argument("--tape",choices=("aggregate","individual","as_reported"),default="aggregate")
    cmd=action.add_parser("dataset-import",help="Nhập manifest Foundation đóng băng với remap root.")
    settings_flags(cmd)
    cmd.add_argument("--name",required=True)
    cmd.add_argument("--manifest",type=Path,required=True)
    cmd.add_argument("--sha256",required=True)
    cmd.add_argument("--tape",choices=("aggregate","individual","as_reported"),default="aggregate")
    cmd=action.add_parser("bootstrap",help="Lập kế hoạch Binance lịch sử; cần --execute để tải.")
    settings_flags(cmd)
    cmd.add_argument("--namespace",default=".")
    cmd.add_argument("--day",type=date.fromisoformat,required=True)
    cmd.add_argument("--days",type=int,default=1)
    cmd.add_argument("--market",choices=("spot","perpetual"),required=True)
    cmd.add_argument("--daily-estimate-mib",type=int,default=32)
    cmd.add_argument("--stop-after-days",type=int,default=1)
    cmd.add_argument("--instrument-key")
    cmd.add_argument("--provider-authorized",action="store_true")
    cmd.add_argument("--execute",action="store_true")
    cmd=action.add_parser("archive-import",help="Nhập tape/ZIP địa phương và xuất Parquet Foundation.")
    settings_flags(cmd)
    cmd.add_argument("--namespace",default=".")
    cmd.add_argument("--day",type=date.fromisoformat,required=True)
    cmd.add_argument("--type",choices=("klines","aggTrades","binance-executions","bybit-trades"),required=True)
    cmd.add_argument("--instrument-key",required=True)
    cmd.add_argument("--file",required=True,help="Tệp tương đối trong data root.")
    cmd.add_argument("--checksum-file")
    cmd.add_argument("--sha256")
    cmd.add_argument("--provider-authorized",action="store_true")
    cmd=action.add_parser("capture",help="Chạy collector Foundation 60–120 giây theo quyền cấp.")
    settings_flags(cmd)
    cmd.add_argument("--namespace",default=".")
    cmd.add_argument("--source",required=True)
    cmd.add_argument("--topic",required=True)
    cmd.add_argument("--instrument-key",required=True)
    cmd.add_argument("--seconds",type=int,default=60)
    cmd.add_argument("--max-messages",type=int,default=4000)
    cmd.add_argument("--discovery-run")
    cmd.add_argument("--provider-authorized",action="store_true")
    cmd.add_argument("--execute",action="store_true")
    cmd=action.add_parser("tardis",help="Xác minh CSV.gz L2 Tardis hoặc chạy fixture.")
    settings_flags(cmd)
    cmd.add_argument("--fixture",action="store_true")
    cmd.add_argument("--day",type=date.fromisoformat,default=date(2026,12,1))
    cmd.add_argument("--exchange",choices=("bybit","binance","binance-futures"),default="bybit")
    cmd.add_argument("--file")
    cmd.add_argument("--sha256")
    cmd.add_argument("--provider-authorized",action="store_true")
    cmd.add_argument("--destination-approved",action="store_true")
    cmd.add_argument("--download",action="store_true")
    cmd=action.add_parser("scenario",help="Kịch bản delta giả định có multiplier và đơn vị được xác minh.")
    for field in ("contracts","gamma","multiplier","shock","underlying-unit","gamma-unit"):
        cmd.add_argument("--"+field,required=True)
    cli=action.add_parser("query",help="Tra cứu Case Library.")
    cli.add_argument("manifest",type=Path)
    cli.add_argument("--family")
    cli.add_argument("--scope")
    cli.add_argument("--cursor",type=int,default=2**63-1)
    cli.add_argument("--limit",type=int,default=10)
    server=action.add_parser("serve",help="Chạy terminal localhost với manifest được chọn.")
    server.add_argument("manifest",type=Path,nargs="+")
    server.add_argument("--port",type=int,default=8765)
    server.add_argument("--host",choices=("127.0.0.1","localhost","0.0.0.0"),default="127.0.0.1")
    server.add_argument("--authorize-external-bind",action="store_true")
    action.add_parser("registry",help="In registry hợp đồng.")
    return p


def capture(args,storage):
    storage.require_real()
    if not 60<=args.seconds<=120 or not 1<=args.max_messages<=10_000:
        raise ValueError("Capture yêu cầu 60–120 giây và tối đa 10.000 frame.")
    ensure_metadata(storage,args.instrument_key)
    if not args.execute:
        emit({"state":"PLAN_ONLY","seconds":args.seconds,"max_messages":args.max_messages,
              "source":args.source,"topic":args.topic,"used_bytes":storage_bytes(storage.root)})
        return 0
    if not args.provider_authorized:
        raise ValueError("Cần quyền nhà cung cấp trước khi mở kết nối.")
    from foundation.__main__ import parser_for_foundation,run
    selected=open_store(storage,args.namespace)
    base=selected.root.parent.parent
    argv=["collect","--root",str(base),"--quota-root",str(storage.root),
          "--quota-mib",str(storage.quota_bytes//(1024**2)),"--storage-authorized",
          "--retention-policy",storage.retention,"--source",args.source,"--topic",args.topic,
          "--instrument-key",args.instrument_key,"--seconds",str(args.seconds),"--max-messages",str(args.max_messages)]
    if args.discovery_run:
        argv.extend(("--discovery-run",args.discovery_run))
    result=run(parser_for_foundation().parse_args(argv))
    emit(result)
    return 0 if result.get("stop_reason") in {"DEADLINE","MESSAGE_CAP"} else 3


def tardis(args):
    from foundation.raw import Record,digest
    from foundation.tardis_l2 import download_sample,replay_tardis,summarize
    from .acquisition import revision
    if args.fixture:
        from datetime import datetime,time,timezone
        ts=int(datetime.combine(args.day,time(),tzinfo=timezone.utc).timestamp())*10**6
        payload=gzip.compress(("exchange,symbol,timestamp,local_timestamp,is_snapshot,side,price,amount\n"+
            "\n".join(f"{args.exchange},XAUTUSDT,{ts+i},{ts+i},"
                      f"{'true' if i==0 else 'false'},{side},{price},{qty}"
                      for i,side,price,qty in [(0,"bid",10,2),(0,"ask",11,3),(1,"bid",10,4)])+"\n").encode())
        rows=list(replay_tardis(payload,args.exchange,args.day))
        emit({"mode":"synthetic","source_status":"BLOCKED_PENDING_HOST_APPROVAL",**summarize(rows)})
        return 0
    storage=policy(args)
    storage.require_real()
    if not args.provider_authorized or sum((bool(args.file),args.download))!=1:
        raise ValueError("Chọn đúng một tệp hoặc tải, với quyền sử dụng nguồn.")
    if args.download:
        if not args.destination_approved:
            emit({"source_status":"BLOCKED_PENDING_HOST_APPROVAL","host":"s3.us-east-1.wasabisys.com"})
            return 3
        with httpx.Client(follow_redirects=False) as client:
            payload=download_sample(client,args.exchange,args.day,destination_authorized=True)
    else:
        if not args.sha256:
            raise ValueError("Tệp nhập Tardis cần SHA-256 do operator kiểm.")
        _,payload=bounded_file(storage,args.file,8*1024**2)
    rows=list(replay_tardis(payload,args.exchange,args.day,compressed_sha=args.sha256))
    if not rows or not any(row["state"]=="READY_TWO_SIDED" for row in rows):
        raise ValueError("Nguồn L2 không có đoạn hai phía có thể sử dụng.")
    store=open_store(storage,"tardis-input")
    run_id=f"tardis:{args.exchange}:{args.day}:{digest(payload)}"
    existing=list(store.iter_stream(run_id,"tardis","archive"))
    raw=(existing[0][0].split(":")[0] if existing else store.append([Record(
        run_id,"tardis","archive","historical_l2",None,0,time_ns(),payload,{},
        {"exchange":args.exchange,"utc_date":args.day.isoformat(),"archive_sha256":digest(payload),
         "native_symbol":"XAUTUSDT","native_sequence":"unknown"})],code_revision=revision()))
    from foundation.raw import canonical_json
    directory=store.root.parent/"normalized"/"tardis-v1"
    directory.mkdir(parents=True,exist_ok=True)
    row_payload=b"".join(canonical_json({**r,"raw_chunk":raw,**{k:str(r[k]) if r[k] is not None else None
                       for k in ("best_bid","best_ask","bid_size","ask_size")}})+b"\n" for r in rows)
    replay_sha=digest(row_payload)
    store.publish_normalized(directory/f"{replay_sha}.jsonl",row_payload)
    report={"mode":"real","source_status":"SCOPED_REPLAY","raw_chunk":raw,"replay_sha256":replay_sha,**summarize(rows)}
    store.publish_normalized(directory/f"{replay_sha}.quality.json",canonical_json(report))
    emit(report)
    return 0


def main(argv=None):
    args=parser().parse_args(argv)
    try:
        require_storage_platform()
        return dispatch(args) or 0
    except SourceError as exc:
        print(f"Nguồn dừng: {exc.state}",file=sys.stderr)
        return 3
    except (OSError,ValueError,RuntimeError,KeyError,sqlite3.Error,InvalidOperation) as exc:
        print(f"Không thể tiếp tục: {exc}",file=sys.stderr)
        return 2


def dispatch(args):
    cmd=args.command
    if cmd=="registry":
        emit(config());return
    if cmd=="scenario":
        from .scenario import conditional_delta
        emit(conditional_delta(**{k:v for k,v in vars(args).items() if k!="command"}));return
    if cmd=="query":
        from .terminal import public
        emit(public(Library(args.manifest).search(cursor=args.cursor,family=args.family,scope=args.scope,limit=args.limit)))
        return
    if cmd=="serve":
        from .terminal import server_for
        server=server_for(args.manifest,args.host,args.port,authorize_external=args.authorize_external_bind)
        print(f"Terminal XAUT đang nghe tại cổng {server.server_port}.",flush=True)
        with server:
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                return
        return
    if cmd=="tardis":
        return tardis(args)
    if cmd=="doctor":
        info={"platform":platform.system(),"python":platform.python_version(),"native_windows":"UNSUPPORTED"}
        if args.profile or args.data_root:
            storage=policy(args)
            used=storage_bytes(storage.root)
            projected=args.projected_hours*args.measured_mib_per_hour*1024**2 if args.measured_mib_per_hour else None
            if args.projected_hours<1 or (args.measured_mib_per_hour is not None and args.measured_mib_per_hour<1):
                raise ValueError("Ước lượng phải dương.")
            info.update(used_bytes=used,quota_bytes=storage.quota_bytes,remaining_bytes=storage.quota_bytes-used,
                        estimate_additional_bytes=projected,estimate_fits=used+projected<=storage.quota_bytes if projected else None,
                        storage_authorized=storage.authorized,retention=storage.retention,datasets=datasets(storage))
        emit(info);return
    if cmd in {"dataset-index","dataset-import","bootstrap","archive-import","capture"}:
        storage=policy(args)
        if cmd=="dataset-index":
            print(register_scan(storage,args.name,subdirs=args.include,tape=args.tape));return
        if cmd=="dataset-import":
            print(import_frozen(storage,args.name,args.manifest,expected_sha=args.sha256,tape=args.tape));return
        if cmd=="capture":
            return capture(args,storage)
        if cmd=="archive-import":
            emit(import_archive(storage,namespace=args.namespace,archive_type=args.type,day=args.day,instrument=args.instrument_key,
                                path=args.file,checksum_file=args.checksum_file,expected_sha=args.sha256,
                                provider_authorized=args.provider_authorized));return
        plan=bootstrap_plan(storage,args.day,args.days,args.market,args.daily_estimate_mib)
        if not args.execute:
            emit(plan);return
        if not args.instrument_key:
            raise ValueError("Bootstrap cần instrument key đã discovery.")
        result=bootstrap(storage,namespace=args.namespace,plan=plan,instrument=args.instrument_key,
                         provider_authorized=args.provider_authorized,stop_after=args.stop_after_days)
        emit(result)
        return 0 if result["stop_reason"]=="BOUND_COMPLETE" else 3
    start=args.start_ns if args.start_ns is not None else day_ns(args.from_utc) if args.from_utc else None
    end=args.end_ns if args.end_ns is not None else day_ns(args.through_utc)+1440*MINUTE if args.through_utc else None
    if any(value is not None and not 0<=value<2**63 for value in (start,end)) or (
            start is not None and end is not None and start>=end):
        raise ValueError("Mốc UTC không hợp lệ.")
    if args.fixture:
        if args.dataset or args.profile or args.data_root:
            raise ValueError("Fixture dùng kho tách riêng. Dùng --root cho output fixture.")
        scopes=synthetic_data()
        metadata,storage=None,None
    else:
        storage=policy(args)
        if not args.dataset and cmd=="inventory":
            emit({"datasets":datasets(storage),"used_bytes":storage_bytes(storage.root)});return
        if not args.dataset:
            raise ValueError("Chọn --dataset đã đăng ký hoặc --fixture.")
        scopes,metadata=real_data(storage,args.dataset,venue=args.venue,instrument=args.instrument,start_ns=start,end_ns=end)
    if cmd=="inventory":
        emit({"dataset":metadata,"mode":"synthetic" if args.fixture else "real",
              "scopes":[{**s.identity,"clock":s.clock,"events":len(s.events),
                         "capabilities":sorted(s.capabilities)} for s in scopes]})
        return
    print(build(scopes,mode="synthetic" if args.fixture else "real",root=args.root,settings=storage,dataset=metadata,
                selected=args.scope,start_ns=start,end_ns=end))


if __name__=="__main__":
    sys.exit(main())
