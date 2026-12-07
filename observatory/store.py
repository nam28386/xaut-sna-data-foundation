"""Immutable Observatory releases and local DuckDB queries."""

from collections import Counter
from dataclasses import replace
from datetime import datetime, timezone
from hashlib import sha256
import json
from math import sqrt
from pathlib import Path
from statistics import fmean, pstdev
import subprocess
from uuid import uuid4

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

from foundation.coverage import verify_digest
from foundation.raw import RawStore
from foundation.replay import BoundedParquetBuffer

from .behavior import Episodes
from .contracts import BUDGET, ROOT, SCHEMAS, VERSION, config
from .settings import fixture_root
from .measure import simulate



def build(scopes, *, mode, root=None, settings=None, dataset=None, selected=None, start_ns=None, end_ns=None):
    if not scopes or start_ns is not None and end_ns is not None and start_ns>=end_ns:
        raise ValueError("Phạm vi replay trống hoặc thứ tự thời gian sai.")
    if mode not in {"real","synthetic"}:
        raise ValueError("Chế độ dataset không hợp lệ.")
    by_name={s.name:s for s in scopes}
    if len(by_name)!=len(scopes) or selected is not None and selected not in by_name:
        raise ValueError("Scope trùng hoặc không tồn tại.")
    plan=[s for s in scopes if selected is None or s.name==selected]
    if mode=="real":
        if settings is None or dataset is None:
            raise ValueError("Build thật cần profile và dataset đã nhập.")
        settings.require_real()
        base,quota_root,quota,retention=settings.output,settings.root,settings.quota_bytes,settings.retention
    else:
        base=fixture_root(root)
        if any((a/".git").exists() or (a/"real"/"manifest.sqlite3").exists()
               for a in (base,*base.parents)) or (base/"datasets").exists():
            raise ValueError("Fixture phải nằm ngoài Git và kho thật.")
        base.mkdir(parents=True,exist_ok=True)
        quota_root,quota,retention=base,BUDGET,"fixture temporary"
    run=f"sna-observatory-v1-{uuid4().hex}"
    revision=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()
    store=RawStore(base/run, namespace=mode, quota_root=quota_root, quota_bytes=quota, chunk_bytes=min(16*1024**2,quota),
                   permission_status="authorized" if mode=="real" else "fixture",retention_policy=retention)
    out=store.root.parent/"normalized"/"observatory-v1"
    out.mkdir(parents=True,exist_ok=False)
    logical_id=(dataset or {}).get("dataset","fixture-v1")
    models=Episodes(logical_id,revision)
    results={table:[] for table in SCHEMAS}
    meta={}
    for original in plan:
        starts=[x for x in (original.start_ns,start_ns) if x is not None]
        ends=[x for x in (original.end_ns,end_ns) if x is not None]
        scope=replace(original,start_ns=max(starts) if starts else None,end_ns=min(ends) if ends else None)
        if scope.start_ns is not None and scope.end_ns is not None and scope.start_ns>scope.end_ns:
            continue
        n=0
        first=last=None
        for measured,states in simulate(scope,peer=by_name.get(scope.peer),contexts=[s for s in scopes if not s.tick_ns]):
            results["measurements"].extend(measured)
            for state in states:
                models.step(state)
                results["states"].append(state)
            for row in measured or states:
                anchor=row["anchor_ns"]
                first=min(first,anchor) if first is not None else anchor
                last=max(last,anchor) if last is not None else anchor
            n+=len(measured)
        meta[scope.name]={"key":scope.key,"venue":scope.venue,"clock":scope.clock,"session":scope.session,
                          "first_ns":str(first) if first is not None else None,
                          "last_ns":str(last) if last is not None else None,
                          "measurements":n,"capabilities":sorted(scope.capabilities)}
    if not any(v["measurements"] for v in meta.values()):
        raise ValueError("Không có quan sát trong cửa sổ đã chọn.")
    models.close({k:int(v["last_ns"]) for k,v in meta.items() if v["last_ns"] is not None})
    results.update(evaluations=models.evaluations,cases=models.cases,case_past=models.case_past,
                   case_now=models.case_now,episodes=models.transitions,outcomes=models.outcomes,
                   outcome_path=models.outcome_path)
    artifacts={}
    for table,schema in SCHEMAS.items():
        arrow=pa.Table.from_pylist(results[table],schema=schema)
        with BoundedParquetBuffer(128*1024**2) as buffer:
            pq.write_table(arrow,buffer)
            content=buffer.getvalue()
        path=out/f"{table}.parquet"
        store.publish_normalized(path,content)
        artifacts[table]={"file":path.name,"rows":len(arrow),"bytes":len(content),"sha256":sha256(content).hexdigest()}
    manifest={"version":VERSION,"run":run,"mode":mode,"revision":revision,
              "generated_utc":datetime.now(timezone.utc).isoformat(),"scopes":meta,"artifacts":artifacts,
              "coverage_by_group":dict(Counter(row["group_id"] for row in results["measurements"])),
              "case_counts":dict(Counter(row["primary_family"] for row in models.cases)),
              "budget_bytes":quota,"dataset":dataset or {"dataset":"fixture-v1","type":"synthetic"},"empirical_validation":"NOT_RUN","independent_release":"NOT_RUN",
              "input_sha256":{k:sha256((ROOT/k).read_bytes()).hexdigest() for k in (
                  "configs/observatory-v1.json","configs/families.json","evidence/remediation-real-data-v2.json",
                  "evidence/final-data-foundation-2026-12-07.json")}}
    path=out/"manifest.json"
    store.publish_normalized(path,json.dumps(manifest,ensure_ascii=False,indent=2).encode())
    return path


FEATURES = ("return","relative_volume","relative_range","flow_imbalance","spread_bps",
            "depth_deficit","impact_efficiency","pullback_depth","near_volume_share","cross_spread_bps")


class Library:
    def __init__(self, manifest):
        self.path=Path(manifest).resolve(strict=True)
        self.manifest=json.loads(self.path.read_text(encoding="utf-8"))
        self.files={}
        if self.manifest["version"]!=VERSION or set(self.manifest["artifacts"])!=SCHEMAS.keys():
            raise ValueError("Manifest Observatory chưa được hỗ trợ.")
        for table,entry in self.manifest["artifacts"].items():
            path=self.path.parent/f"{table}.parquet"
            if entry["file"]!=path.name or path.resolve(strict=True)!=path:
                raise ValueError("Đường dẫn Parquet bất hợp lệ.")
            verify_digest(path,entry["sha256"])
            content=pq.ParquetFile(path)
            if not content.schema_arrow.equals(SCHEMAS[table]) or content.metadata.num_rows!=entry["rows"]:
                raise ValueError("Sai schema hoặc số dòng Parquet.")
            self.files[table]=path

    def connection(self):
        db=duckdb.connect(":memory:",config={"threads":1})
        for table,path in self.files.items():
            db.read_parquet(str(path)).create_view(table)
        return db

    @staticmethod
    def rows(db,query,params=()):
        cursor=db.execute(query,params)
        columns=[c[0] for c in cursor.description]
        return [dict(zip(columns,row,strict=True)) for row in cursor.fetchall()]

    def series(self,scope,cursor,*,groups=(),scale=None,after=0,limit=3000):
        expr="scope=? AND anchor_ns<=? AND anchor_ns>=?"
        args=[scope,cursor,after]
        if groups:
            expr+=" AND group_id IN ("+",".join("?" for _ in groups)+")"
            args.extend(groups)
        if scale:
            expr+=" AND scale=?"
            args.append(scale)
        with self.connection() as db:
            return self.rows(db,f"SELECT * FROM (SELECT * FROM measurements WHERE {expr} "
                             "ORDER BY anchor_ns DESC, group_id, scale LIMIT ?) ORDER BY anchor_ns, group_id, scale",
                             [*args,min(4000,limit)])

    def state(self,scope,cursor):
        with self.connection() as db:
            rows=self.rows(db,"SELECT * FROM states WHERE scope=? AND anchor_ns<=? "
                           "ORDER BY anchor_ns DESC, scale='M1' DESC LIMIT 1",[scope,cursor])
            return rows[0] if rows else None

    def families(self,scope,cursor):
        with self.connection() as db:
            return self.rows(db,"SELECT family_id,status,count(*) AS n FROM evaluations WHERE scope=? AND anchor_ns<=? "
                             "GROUP BY ALL ORDER BY family_id,status",[scope,cursor])

    def search(self,*,cursor,scope=None,family=None,after=None,instrument=None,phase=None,quality=None,
               market_state=None,vsa=None,flow=None,liquidity=None,limit=50):
        sql="""SELECT c.*, phase_now.phase AS current_phase
                 FROM cases c
                 LEFT JOIN LATERAL (
                    SELECT phase FROM episodes e WHERE e.case_id=c.case_id AND e.observed_ns<=?
                    AND e.reason<>'Hết phạm vi replay đã chọn.'
                    ORDER BY e.observed_ns DESC LIMIT 1
                 ) phase_now ON true
                 JOIN case_now n ON n.case_id=c.case_id
                 WHERE c.anchor_ns<=?"""
        args=[cursor,cursor]
        for clause,value in (
            ("c.scope=?",scope),("c.anchor_ns>=?",after),("c.instrument_key=?",instrument),
            ("phase_now.phase=?",phase),("c.quality=?",quality),
            ("map_extract_value(c.dimensions,'price')=?",market_state),
            ("map_extract_value(c.dimensions,'flow')=?",flow),
            ("map_extract_value(c.dimensions,'liquidity')=?",liquidity),
        ):
            if value is not None and value!="":
                sql+=" AND "+clause
                args.append(value)
        if family:
            sql+=" AND (c.primary_family=? OR list_contains(c.secondary_families,?))"
            args.extend((family,family))
        if vsa in {"high","low"}:
            sql+=(" AND map_extract_value(n.values,'relative_volume') "+(">=" if vsa=="high" else "<")+" 1")
        sql+=" ORDER BY c.anchor_ns DESC,c.case_id LIMIT ?"
        args.append(min(250,max(1,limit)))
        with self.connection() as db:
            return self.rows(db,sql,args)

    def detail(self,case_id,cursor,*,outcomes=False):
        with self.connection() as db:
            cases=self.rows(db,"SELECT * FROM cases WHERE case_id=? AND anchor_ns<=?",[case_id,cursor])
            if not cases:
                return None
            result={"case":cases[0]}
            for name,table in (("past","case_past"),("now","case_now"),("transitions","episodes")):
                causal = " AND reason<>'Hết phạm vi replay đã chọn.'" if table=="episodes" else ""
                result[name]=self.rows(db,f"SELECT * FROM {table} WHERE case_id=? AND observed_ns<=?{causal} ORDER BY observed_ns",
                                       [case_id,cursor])
            if outcomes:
                out=self.rows(db,"SELECT * FROM outcomes WHERE case_id=? AND observed_ns<=?",[case_id,cursor])
                result["outcome"]=out[0] if out else None
                result["outcome_path"]=self.rows(db,"SELECT * FROM outcome_path WHERE case_id=? AND observed_ns<=? "
                                                  "ORDER BY observed_ns",[case_id,cursor])
            result["similarity"]=self.similarity(db,result["case"],result["now"][0]["values"])
        return result

    def similarity(self,db,case,values):
        priors=self.rows(db,"""SELECT c.case_id,c.primary_family,c.anchor_ns,n.values
                         FROM cases c JOIN case_now n USING(case_id)
                         WHERE c.scope=? AND c.scale=? AND c.replay_clock=? AND c.anchor_ns<?
                         ORDER BY c.anchor_ns,c.case_id LIMIT 1500""",
                         [case["scope"],case["scale"],case["replay_clock"],case["anchor_ns"]])
        references=list({row["anchor_ns"]:row for row in priors}.values())[:config()["parameters"]["reference_set_limit"]]
        norms={}
        for feature in FEATURES:
            history=[float(row["values"][feature]) for row in references if row["values"].get(feature) is not None]
            if len(history)>=3 and pstdev(history)>0 and values.get(feature) is not None:
                norms[feature]=(fmean(history),pstdev(history))
        results=[]
        for row in priors:
            shared=[k for k in norms if row["values"].get(k) is not None]
            if len(shared)>=3:
                distance=sqrt(fmean(((float(row["values"][k])-float(values[k]))/norms[k][1])**2 for k in shared))
                results.append({"case_id":row["case_id"],"family":row["primary_family"],
                                "distance":round(distance,6),"shared":shared})
        ranked=sorted(results,key=lambda row:(row["distance"],row["case_id"]))
        return {"reference_id":sha256("|".join(r["case_id"] for r in references).encode()).hexdigest()[:20],
                "reference_count":len(references),"reference_cutoff_ns":case["anchor_ns"],
                "features":list(norms),"similar":ranked[:5],"contrasting":list(reversed(ranked[-5:]))}

    def transitions(self,scope,cursor,limit=150):
        with self.connection() as db:
            return self.rows(db,"SELECT * FROM episodes WHERE scope=? AND observed_ns<=? AND reason<>'Hết phạm vi replay đã chọn.' "
                             "ORDER BY observed_ns DESC LIMIT ?",[scope,cursor,limit])


    def diagnostics(self,scope,cursor,*,after=0,by_scale=False,followup=False):
        grouping="family_id, scale" if by_scale else "family_id"
        case_grouping="c.primary_family, c.scale" if by_scale else "c.primary_family"
        keys=lambda row:(row["family_id"],row.get("scale"))
        with self.connection() as db:
            count_rows=self.rows(db,f"""
                SELECT {grouping}, count(*) FILTER (WHERE eligible) AS eligible_anchors,
                       count(*) FILTER (WHERE status='CANDIDATE_DETECTED') AS candidate_anchors
                FROM evaluations WHERE scope=? AND anchor_ns BETWEEN ? AND ?
                GROUP BY {grouping} ORDER BY {grouping}
            """,[scope,after,cursor])
            scale="c.scale," if by_scale else ""
            case_rows=self.rows(db,f"""
                SELECT c.primary_family AS family_id,{scale} count(*) AS candidate_episodes,
                       sum(CASE WHEN list_count(c.secondary_families)>0 THEN 1 ELSE 0 END) AS overlap_episodes,
                       count(c.parent_case_id) AS parent_linked, count(c.previous_case_id) AS prior_episode_linked,
                       count(*) FILTER(WHERE e.n IS NOT NULL) AS episodes_with_observed_transition,
                       sum(coalesce(e.n,0)) AS observed_episode_transitions,
                       sum(coalesce(e.censored,0)) AS quality_censored,
                       avg(CAST(e.duration_ns AS DOUBLE)/1e9) AS mean_observed_duration_seconds
                FROM cases c LEFT JOIN (
                    SELECT case_id, count(*) AS n, max(observed_ns)-min(observed_ns) AS duration_ns,
                           count(*) FILTER(WHERE phase='CENSORING') AS censored
                    FROM episodes WHERE observed_ns<=? AND reason<>'Hết phạm vi replay đã chọn.' GROUP BY case_id
                ) e USING(case_id) WHERE c.scope=? AND c.anchor_ns BETWEEN ? AND ?
                GROUP BY {case_grouping}
            """,[cursor,scope,after,cursor])
            quality_rows=self.rows(db,f"""
                SELECT c.primary_family AS family_id,{scale} c.quality,count(*) AS n
                FROM cases c WHERE c.scope=? AND c.anchor_ns BETWEEN ? AND ?
                GROUP BY {case_grouping}, c.quality
            """,[scope,after,cursor])
            by_case={keys(x):x for x in case_rows}
            qualities={}
            for x in quality_rows:
                qualities.setdefault(keys(x),{})[x["quality"]]=x["n"]
            for row in count_rows:
                row.update(by_case.get(keys(row),{"candidate_episodes":0,"overlap_episodes":0}))
                row["case_quality_counts"]=qualities.get(keys(row),{})
                row["repeated_case_within_episode"]=0  # Case IDs are emitted once per episode.
                row["activation_rate"]=(row["candidate_anchors"]/row["eligible_anchors"] if row["eligible_anchors"] else None)
            result={"rows":count_rows,"independent_sample_size":None,"at_ns":cursor}
            if followup:
                result["retrospective"]=self.rows(db,f"""
                    SELECT c.primary_family AS family_id,{scale}
                           count(o.case_id) AS available_followup,
                           count(o.case_id) FILTER(WHERE o.status='RUN_CENSORED') AS run_censored
                    FROM cases c LEFT JOIN outcomes o ON c.case_id=o.case_id AND o.observed_ns<=?
                    WHERE c.scope=? AND c.anchor_ns BETWEEN ? AND ? GROUP BY {case_grouping}
                    ORDER BY {case_grouping}
                """,[cursor,scope,after,cursor])
            return result
