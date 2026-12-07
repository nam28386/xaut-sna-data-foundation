"""Entrypoint for inventory, offline build, replay, query and the local terminal."""

import argparse
import json
from pathlib import Path

from .contracts import REAL_ROOT, config
from .data import real_data, synthetic_data
from .store import Library, build


def main():
    parser=argparse.ArgumentParser(description="XAUT SNA Observatory · công cụ quan sát offline")
    action=parser.add_subparsers(dest="command",required=True)
    for cmd,helptext in (("inventory","Kiểm kê dữ liệu"),("demo","Đo lường, replay và tạo case"),
                         ("replay","Replay một cửa sổ dữ liệu đã kiểm")):
        p=action.add_parser(cmd,help=helptext)
        p.add_argument("--fixture",action="store_true",help="Dùng dữ liệu tổng hợp có nhãn.")
        if cmd!="inventory":
            p.add_argument("--root",type=Path)
            p.add_argument("--scope")
            p.add_argument("--start-ns",type=int)
            p.add_argument("--end-ns",type=int)
    cli=action.add_parser("query",help="Tra cứu Case Library.")
    cli.add_argument("manifest",type=Path)
    cli.add_argument("--family")
    cli.add_argument("--scope")
    cli.add_argument("--cursor",type=int,default=2**63-1)
    cli.add_argument("--limit",type=int,default=10)
    server=action.add_parser("serve",help="Chạy terminal trên máy cục bộ.")
    server.add_argument("manifest",type=Path)
    server.add_argument("--port",type=int,default=8765)
    server.add_argument("--host",choices=("127.0.0.1","localhost","0.0.0.0"),default="127.0.0.1")
    action.add_parser("registry",help="In registry hợp đồng.")
    args=parser.parse_args()
    if args.command=="registry":
        print(json.dumps(config(),ensure_ascii=False,indent=2))
        return
    if args.command=="query":
        from .terminal import public
        rows=Library(args.manifest).search(cursor=args.cursor,family=args.family,scope=args.scope,limit=args.limit)
        print(json.dumps(public(rows),ensure_ascii=False,indent=2))
        return
    if args.command=="serve":
        from .terminal import server_for
        server=server_for(args.manifest,args.host,args.port)
        print(f"Terminal XAUT đang nghe tại cổng {server.server_port}.",flush=True)
        with server:
            server.serve_forever()
        return
    scopes=synthetic_data() if args.fixture else real_data()
    if args.command=="inventory":
        print(json.dumps({"chế_độ":"synthetic" if args.fixture else "real",
              "phạm_vi":[{**s.identity,"clock":s.clock,"events":len(s.events)} for s in scopes]},ensure_ascii=False,indent=2))
        return
    result=build(scopes,mode="synthetic" if args.fixture else "real",root=args.root,selected=args.scope,
                 start_ns=args.start_ns,end_ns=args.end_ns)
    print(result)


if __name__=="__main__":
    main()
