"""Read-only browser API and local assets for a pinned Parquet manifest."""

from decimal import Decimal
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .contracts import config
from .store import Library

ASSETS=Path(__file__).parent/"static"


def public(value):
    if isinstance(value,list):
        return [public(item) for item in value]
    if isinstance(value,dict):
        return {k:(str(v) if k.endswith("_ns") and isinstance(v,int) else public(v)) for k,v in value.items()}
    if isinstance(value,Decimal):
        return str(value)
    return value


def markdown(detail):
    case=detail["case"]
    chunks=[f"# {case['primary_family']} · {case['case_id']}","",case["premise"],"",
            f"- Phạm vi: {case['scope']} · {case['scale']}",f"- Neo UTC ns: {case['anchor_ns']}",
            f"- Chất lượng: {case['quality']}","","## Bằng chứng tại NOW",""]
    for title,field in (("Hỗ trợ","supporting"),("Phản chứng và giới hạn","contradicting"),
                        ("Giả thuyết cạnh tranh","hypotheses"),("Điều chưa biết","unknowns")):
        chunks.extend(["",f"### {title}","",*[f"- {x}" for x in case[field]]])
    chunks.extend(["","## Vô hiệu hóa","",case["invalidation"],"","## VSA","",case["vsa_notes"],
                   "","## Lineage","",*[f"- `{ref}`" for ref in case["raw_refs"]]])
    if detail.get("outcome"):
        outcome=detail["outcome"]
        chunks.extend(["","## Hậu nghiệm","",f"- Trạng thái: {outcome['status']}",
                       *[f"- {k}: {v}" for k,v in outcome["values"].items() if v is not None]])
    if detail.get("outcome_path"):
        chunks.extend(["","### Đường giá đã quan sát","",
                       "| UTC ns | Giá |", "|---|---|",
                       *[f"| {row['observed_ns']} | {row['price']} |" for row in detail["outcome_path"]]])
    return "\n".join(chunks)+"\n"


def server_for(manifest,host="127.0.0.1",port=8765,*,authorize_external=False):
    paths=[manifest] if isinstance(manifest,(str,Path)) else list(manifest)
    libraries={}
    for i,path in enumerate(paths):
        library=Library(path)
        libraries[str(i)]=library
    if not libraries or host not in {"127.0.0.1","localhost","0.0.0.0"}:
        raise ValueError("Chỉ hỗ trợ terminal localhost hoặc bind có quyền riêng.")
    if host=="0.0.0.0" and not authorize_external:
        raise ValueError("Bind ngoài localhost cần --authorize-external-bind.")

    def manifest_view(library):
        m=library.manifest
        allowed={"run","mode","version","revision","generated_utc","coverage_by_group","case_counts","budget_bytes",
                 "empirical_validation","independent_release"}
        scopes={key:{field:value for field,value in info.items() if field in
                     {"key","venue","clock","session","first_ns","last_ns","measurements","capabilities"}}
                for key,info in m["scopes"].items()}
        dataset=m.get("dataset",{})
        return {**{k:v for k,v in m.items() if k in allowed},"scopes":scopes,
                "dataset":{k:v for k,v in dataset.items() if k in {"dataset","type","limitations","tape"}}}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self,format,*args):
            pass  # Do not restate case IDs or search filters in access logs.

        def respond(self,value,*,status=HTTPStatus.OK,kind="application/json; charset=utf-8",download=None):
            if isinstance(value,bytes):
                body=value
            elif isinstance(value,str):
                body=value.encode()
            else:
                body=json.dumps(public(value),ensure_ascii=False,allow_nan=False).encode()
            self.send_response(status)
            self.send_header("Content-Type",kind)
            self.send_header("Content-Length",str(len(body)))
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Referrer-Policy","no-referrer")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'self'")
            if download:
                self.send_header("Content-Disposition",f'attachment; filename="{download}"')
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError,ConnectionResetError):
                pass

        def do_GET(self):
            try:
                origin=self.headers.get("Host","").split(":",1)[0].lower()
                if host!="0.0.0.0" and origin not in {"127.0.0.1","localhost"}:
                    return self.respond({"error":"Host loopback không hợp lệ."},status=HTTPStatus.FORBIDDEN)
                route=urlsplit(self.path)
                if route.scheme or route.netloc or ".." in route.path or "%" in route.path:
                    return self.respond({"error":"Tuyến yêu cầu không hợp lệ."},status=HTTPStatus.BAD_REQUEST)
                if len(route.query)>4096:
                    raise ValueError("Bộ lọc quá dài.")
                q=parse_qs(route.query,max_num_fields=24)
                def get(key,default=None):
                    result=q.get(key)
                    return result[0] if result else default
                def number(key,default):
                    value=int(get(key,default))
                    if not 0<=value<=2**63-1:
                        raise ValueError("Mốc thời gian hoặc giới hạn không hợp lệ.")
                    return value
                static={"/":("index.html","text/html"),"/style.css":("style.css","text/css"),
                        "/app.js":("app.js","text/javascript")}
                if route.path in static:
                    filename,mime=static[route.path]
                    return self.respond((ASSETS/filename).read_bytes(),kind=mime+"; charset=utf-8")
                selection=get("dataset","0")
                library=libraries.get(selection)
                if library is None:
                    raise ValueError("Dataset terminal không tồn tại.")
                if route.path=="/api/datasets":
                    return self.respond([{"id":key,"mode":lib.manifest["mode"],
                                          "label":lib.manifest.get("dataset",{}).get("dataset","Observatory")+" · "+lib.manifest["run"][-8:]}
                                         for key,lib in libraries.items()])
                if route.path=="/api/health":
                    return self.respond({"status":"OK","mode":library.manifest["mode"],"run":library.manifest["run"]})
                if route.path=="/api/manifest":
                    return self.respond(manifest_view(library))
                if route.path=="/api/registry":
                    return self.respond(config())
                scope=get("scope")
                if scope and scope not in library.manifest["scopes"]:
                    raise ValueError("Phạm vi không tồn tại.")
                cursor=number("cursor",2**63-1)
                if route.path=="/api/series":
                    groups=tuple(filter(None,get("groups","").split(",")))
                    if set(groups)-config()["measurements"].keys():
                        raise ValueError("Nhóm đo không hợp lệ.")
                    return self.respond(library.series(scope,cursor,groups=groups,scale=get("scale"),
                                                       after=number("after",0),limit=number("limit",3000)))
                if route.path=="/api/state":
                    return self.respond(library.state(scope,cursor))
                if route.path=="/api/families":
                    return self.respond(library.families(scope,cursor))
                if route.path=="/api/episodes":
                    return self.respond(library.transitions(scope,cursor))
                if route.path=="/api/diagnostics":
                    return self.respond(library.diagnostics(scope,cursor,after=number("after",0),
                                        by_scale=get("by_scale")=="1",followup=get("outcome")=="1"))
                if route.path=="/api/cases":
                    return self.respond(library.search(scope=scope,cursor=cursor,family=get("family"),
                        after=number("after",0),instrument=get("instrument"),phase=get("phase"),
                        quality=get("quality"),market_state=get("market_state"),vsa=get("vsa"),
                        flow=get("flow"),liquidity=get("liquidity"),limit=number("limit",50)))
                if route.path.startswith("/api/cases/"):
                    case=route.path.removeprefix("/api/cases/")
                    if len(case)!=24 or any(c not in "0123456789abcdef" for c in case):
                        raise ValueError("Mã case không hợp lệ.")
                    detail=library.detail(case,cursor,outcomes=get("outcome")=="1")
                    if detail:
                        if get("format")=="md":
                            return self.respond(markdown(detail),kind="text/markdown; charset=utf-8",download=case+".md")
                        return self.respond(detail,download=case+".json" if get("format")=="json" else None)
                return self.respond({"error":"Không tìm thấy tài nguyên."},status=HTTPStatus.NOT_FOUND)
            except ValueError as exc:
                return self.respond({"error":str(exc)},status=HTTPStatus.BAD_REQUEST)
            except Exception:
                return self.respond({"error":"Không đọc được bảng của dataset đã chọn."},
                                    status=HTTPStatus.INTERNAL_SERVER_ERROR)

    return ThreadingHTTPServer((host,port),Handler)
