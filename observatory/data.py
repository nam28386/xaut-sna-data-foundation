"""Adapters for retained Foundation V2 inputs and an explicitly synthetic fixture."""

from collections import defaultdict
from decimal import Decimal
from heapq import nlargest, nsmallest
import json
from pathlib import Path

from foundation.coverage import ArtifactEvidence, verify_digest
from foundation.depth import native_fields
from foundation.replay import replay_books
from foundation.trades import unique_trade_rows

from .contracts import MINUTE, REAL_ROOT, ROOT, SECOND, config
from .measure import Event, Scope

ARCHIVE_CLOCK = "archive_event_utc_simulated"
LIVE_CLOCK = "collector_receive_utc"
FINAL_INPUT = ROOT / "evidence/final-data-foundation-2026-12-07.json"
REPLAY_INPUT = ROOT / "evidence/remediation-real-data-v2.json"


def book_events(audit, session, parent):
    key = session["instrument_key"]
    venue, market, symbol, _ = key.split(":")
    protocol = "bybit" if venue == "bybit" else "binance_usdm"
    snapshots = []
    if session.get("snapshot_artifact"):
        ref = session["snapshot_artifact"]["chunk"]+":0"
        env, body = audit.raw(ref)
        snapshots.append((ref,env,body))
    maximum = config()["parameters"]["depth_levels"]
    frontiers = {}
    for i,(row, book, message) in enumerate(replay_books(audit.raw_stream(session),protocol=protocol,symbol=symbol,
                                                       instrument_key=key,initial_snapshots=snapshots)):
        additions = ()
        if isinstance(message,dict) and (row["state"]=="VALID_REPLAY" or row["reason"]=="awaiting_delta_bridge"):
            native,_ = native_fields(message,protocol,row["kind"])
            additions = tuple((side,Decimal(p),Decimal(q)) for side,entries in zip(("bid","ask"),native)
                              for p,q in entries)
            if row["kind"]=="snapshot":
                frontiers = {"bid":min(book.level_bid,default=None),"ask":max(book.level_ask,default=None)}
        for side in ("bid","ask"):
            price = row[f"best_{side}"]
            p = Decimal(price) if price is not None else None
            row[f"best_{side}"]=p
            row[f"{side}_size"]=getattr(book,f"level_{side}").get(p)
        levels = []
        if row["state"]=="VALID_REPLAY":
            for side,choose in (("bid",nlargest),("ask",nsmallest)):
                boundary=frontiers.get(side)
                positions=getattr(book,f"level_{side}")
                available = (p for p in positions if venue != "binance" or boundary is not None
                             and (p>=boundary if side=="bid" else p<=boundary))
                levels.extend((side,p,positions[p]) for p in choose(maximum,available))
            if venue=="binance" and any(frontiers.get(side) is None or not any(
                    s==side and p==row[f"best_{side}"] for s,p,_ in levels) for side in ("bid","ask")):
                row["state"]="PARTIAL"
        yield Event(row["input_ready_ts_ns"],"book",{**row,"updates":additions,"levels":levels},parent,i)


def real_data():
    m = json.loads(FINAL_INPUT.read_text())
    proof = json.loads(REPLAY_INPUT.read_text())
    if Path(m["storage"]["root"]) != REAL_ROOT:
        raise ValueError("Unexpected authorized storage")
    verify_digest(FINAL_INPUT,proof["input_manifest_sha256"])
    audit = ArtifactEvidence(m)
    scoped = []
    soak = m["core_and_options_soak"]
    derived = {s["connection_id"]:s for s in proof["sessions"]}
    for data in derived.values():
        for items in data["artifacts"].values():
            for artifact in items:
                verify_digest(audit.path(artifact["path"]),artifact["sha256"])
    meta = lambda key:audit.metadata[key][0]
    historic = defaultdict(lambda:defaultdict(list))
    for a in m["artifacts"]:
        if "/normalized/historical/" not in a["path"] or "venue=binance" not in a["path"]:
            continue
        for table,row in audit.rows(a["id"]):
            if not audit.supports("bars" if table.endswith("/bars") else "signed_trades",table,row):
                raise ValueError("Historical normalized record does not match its raw archive")
            kind="bar" if table.endswith("/bars") else "trade"
            ts=row["end_ts_ns"] if kind=="bar" else row["event_ts_ns"]
            historic[row["instrument_key"]][kind].append(Event(ts,kind,row,a["sha256"],row["csv_line"]))
    for key,tables in historic.items():
        if not tables["bar"]:
            continue
        prod = meta(key)
        name="archive-"+prod["market_type"]
        scoped.append(Scope(name,key,"binance","2026-12-01",ARCHIVE_CLOCK,tables["bar"]+tables["trade"],MINUTE,
                            prod,{"bars","trades","signed_trades"}))
    core=[]
    for key, tape in soak["trade_artifacts"].items():
        prod=meta(key)
        s=next(s for s in soak["sessions"] if s["instrument_key"]==key
               and (s["topic"].startswith("orderbook.") or "depth@" in s["topic"]))
        run = derived[s["connection_id"]]
        parent = run["artifacts"]["book_updates"][0]["sha256"]
        events = list(book_events(audit,s,parent))
        bars = soak["bar_artifacts"].get(key,[])
        ready_bars = []
        for table,row in audit.rows_from(bars):
            if not audit.supports("bars", table, row):
                raise ValueError("Live bar does not match bound REST input")
            artifact=next(p for p in bars if audit.partition(audit.path(p["path"]))[0]==table)
            ready_bars.append(Event(row["receive_ts_ns"],"bar",row,audit.artifacts[audit.paths[audit.path(artifact["path"])]]["sha256"]))
        events.extend(ready_bars)
        all_trades=[]
        parents={}
        for p in tape:
            artifact=audit.artifacts[audit.paths[audit.path(p["path"])]]
            for _,row in audit.rows(artifact["id"]):
                if row["instrument_key"]!=key or not audit.trade_matches(row):
                    raise ValueError("Live trade does not match selected native input")
                all_trades.append(row)
                parents[row["raw_ref"]]=artifact["sha256"]
        clean = unique_trade_rows(sorted(all_trades,key=lambda r:r["receive_ts_ns"]),max_trades=50_000)
        for i,row in enumerate(clean):
            events.append(Event(row["receive_ts_ns"],"trade",row,parents[row["raw_ref"]],i))
        caps={"trades","signed_trades","bbo","l2_snapshot","l2_delta","cross_venue_quotes"}
        if ready_bars:
            caps.add("bars")
        scope = Scope("live-"+prod["venue"],key,prod["venue"],s["connection_id"],LIVE_CLOCK,events,
                      config()["parameters"]["live_step_seconds"]*SECOND,prod,caps)
        core.append(scope)
    if len(core)==2:
        core[0].peer=core[1].name
        core[1].peer=core[0].name
    scoped.extend(core)
    contexts={}
    for a in m["artifacts"]:
        path = a["path"]
        if "/futures_state/" in path:
            kind="futures"
        elif "/normalized/option_chain/" in path:
            kind="options"
        elif "/instruments/" in path and "/market_type=dated_future/" in path:
            kind="instrument"
        else:
            continue
        for table,row in audit.rows(a["id"]):
            key=row["instrument_key"]
            if kind!="instrument" and (key not in audit.metadata or not audit.derivative_matches(row,table)):
                continue
            ts=row.get("receive_ts_ns")
            if ts is None:
                continue
            metadata=meta(key)
            if kind=="options":
                group=(metadata["venue"],metadata["quote"],metadata["settle"],metadata.get("underlying_reference"))
                marker="-".join(str(v or "unknown") for v in group).replace("/","-")
                name=f"options-{marker}"
                scope=contexts.setdefault(name,Scope(name,key,metadata["venue"],"retained-options",LIVE_CLOCK,[],None,metadata))
                row={**row,"option_terms":{k:metadata.get(k) for k in (
                    "base","quote","settle","quantity_unit","contract_multiplier","underlying_reference")}}
            else:
                name=f"context-{metadata['venue']}-{metadata['symbol']}"
                scope=contexts.setdefault(name,Scope(name,key,metadata["venue"],"retained-context",LIVE_CLOCK,[],None,metadata))
            scope.events.append(Event(ts,kind,row,a["sha256"]))
    scoped.extend(contexts.values())
    return scoped


def synthetic_data(minutes=140):
    import math
    start = 1_800_000_000_000_000_000
    start -= start % (60*MINUTE)
    venue = "synthetic"
    names = ("fixture-primary","fixture-peer")
    scopes = []
    for lane,name in enumerate(names):
        key=f"{venue}{lane}:perpetual:XAUTUSDT:"+(str(lane)*64)
        data=[]
        meta={"venue":f"{venue}{lane}","base":"XAUT","quote":"USDT","settle":"USDT",
              "market_type":"perpetual","tick_size":Decimal("0.1")}
        for i in range(minutes):
            t=start+i*MINUTE
            path = Decimal(str(round(4100+0.31*i+3.8*math.sin(i/8)+1.4*math.sin(i/2.5)+lane*0.26,2)))
            qty=Decimal(2+(i%7))
            ref=f"synthetic:{lane}:{i}"
            common={"receive_ts_ns":t,"publish_ts_ns":t,"event_ts_ns":t,"instrument_key":key}
            data.append(Event(t,"trade",{**common,"raw_ref":ref+":trade","native_trade_id":str(i),"native_id_scope":"fixture",
                        "price":path,"quantity":qty,"aggregation":"individual","native_quantity_unit":"XAUT",
                        "taker_side":"SELL" if i%6<2 else "BUY"},"fixture-v1"))
            t_close=t+MINUTE
            data.append(Event(t_close,"bar",{**common,"receive_ts_ns":t_close,"end_ts_ns":t_close,"is_final":True,
                        "raw_ref":ref+":bar","open":path-Decimal("0.4"),"high":path+Decimal("0.6"),
                        "low":path-Decimal("0.6"),"close":path,"volume":qty},"fixture-v1"))
            for j in range(3):
                bt=t_close-100_000_000+j*100_000_000
                bid, ask = path-Decimal(".2"), path+Decimal(".2")+Decimal(j%2)*Decimal(".1")
                q = qty+Decimal(j)
                r={**common,"receive_ts_ns":bt,"publish_ts_ns":bt,"input_ready_ts_ns":bt,"event_ts_ns":bt,
                   "raw_ref":ref+f":book:{j}","state":"VALID_REPLAY","reason":"applied",
                   "stream_epoch":"fixture-primary-epoch","kind":"snapshot" if j==0 else "delta",
                   "best_bid":bid,"best_ask":ask,"bid_size":q,"ask_size":q+1,
                   "levels":[("bid",bid,q),("ask",ask,q+1)],"updates":[("bid",bid,q),("ask",ask,q+1)]}
                data.append(Event(bt,"book",r,"fixture-v1",j))
        # This fixture uses bar-close anchors, keeping known quote frames on both sides of each anchor.
        scopes.append(Scope(name,key,meta["venue"],"fixture-session",LIVE_CLOCK,data,MINUTE,meta,
                            {"bars","trades","signed_trades","bbo","l2_delta","l2_snapshot","cross_venue_quotes"},
                            names[1-lane]))
    return scopes
