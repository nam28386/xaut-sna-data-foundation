"""Adapters for retained Foundation V2 inputs and an explicitly synthetic fixture."""

from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from heapq import nlargest, nsmallest
import json
import pyarrow.parquet as pq

from foundation.coverage import instrument_parts
from foundation.depth import native_fields
from foundation.replay import replay_books
from foundation.trades import unique_trade_rows

from .contracts import MINUTE, SECOND, config
from .datasets import open_dataset
from .measure import Event, Scope

ARCHIVE_CLOCK = "archive_event_utc_simulated"
LIVE_CLOCK = "collector_receive_utc"


def book_events(audit, session, parent):
    key = session["instrument_key"]
    venue, market, symbol, _ = key.split(":")
    protocol = "bybit" if venue == "bybit" else "binance_spot" if market == "spot" else "binance_usdm"
    snapshots = []
    if session.get("snapshot_artifact"):
        ref = session["snapshot_artifact"]["chunk"]+":0"
        env, body = audit.raw(ref)
        if env["connection_id"] != session["snapshot_artifact"]["connection_id"]:
            raise ValueError("Snapshot khác connection đã xác minh.")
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


def utc_day(stamp):
    return datetime.fromtimestamp(stamp//SECOND,tz=timezone.utc).date().isoformat()


def real_data(settings, dataset, *, venue=None, instrument=None, start_ns=None, end_ns=None):
    """Create scoped event streams from any registered Foundation dataset."""
    spec,audit,source_hash=open_dataset(settings,dataset)
    tape=spec["archive_tape"]
    history=defaultdict(list)
    trades=defaultdict(list)
    bars=defaultdict(list)
    contexts={}
    book_connections={}
    date_margin=24*60*MINUTE
    total=0

    def selected(key,stamp=None):
        product,_,symbol=instrument_parts(key)
        return (not venue or product==venue) and (not instrument or instrument in {symbol,key}) and (
            stamp is None or (start_ns is None or stamp>=start_ns-date_margin)
            and (end_ns is None or stamp<=end_ns))

    for item in audit.artifacts.values():
        path=audit.path(item["path"])
        if path.suffix!=".parquet":
            continue
        kind,venue_name,_=audit.partition(path)
        if venue and venue_name!=venue:
            continue
        if kind in {"book_updates","option_book_updates"}:
            # Raw replay below revalidates depth states. The normalized files supply
            # stream identities and evidence of the earlier normalization step.
            for batch in pq.ParquetFile(path).iter_batches(columns=["connection_id","instrument_key","raw_ref"]):
                for r in batch.to_pylist():
                    if r["connection_id"] not in book_connections and selected(r["instrument_key"]):
                        env,_=audit.raw(r["raw_ref"])
                        if env["channel"]!="ws_raw":
                            continue
                        if env["instrument_key"]!=r["instrument_key"] or env["connection_id"]!=r["connection_id"]:
                            raise ValueError("L2 normalized không cùng danh tính với raw.")
                        book_connections[r["connection_id"]]=(env,item["sha256"])
            continue
        if kind not in {"historical/bars","historical/trades","live/bars","trades",
                        "option_trades","futures_state","option_chain","instruments"}:
            continue
        for table,row in audit.rows(item["id"]):
            key=row["instrument_key"]
            stamp=row.get("receive_ts_ns") or row.get("event_ts_ns")
            if not selected(key,stamp) or key not in audit.metadata:
                continue
            metadata=audit.metadata[key][0]
            name=metadata["venue"]
            if table.startswith("historical/"):
                k="bar" if table.endswith("/bars") else "trade"
                if k=="trade" and row["aggregation"]!=tape:
                    continue
                if not audit.supports("bars" if k=="bar" else "signed_trades",table,row):
                    raise ValueError("Archive chuẩn hóa không khớp raw hoặc đơn vị nguồn.")
                time=row["end_ts_ns"] if k=="bar" else row["event_ts_ns"]
                history[key,utc_day(row["event_ts_ns"])].append(Event(time,k,row,item["sha256"],row["csv_line"]))
            elif table=="live/bars":
                if not audit.supports("bars",table,row):
                    raise ValueError("Nến không khớp request REST.")
                bars[key].append(Event(row["receive_ts_ns"],"bar",row,item["sha256"]))
            elif table in {"trades","option_trades"}:
                if not audit.trade_matches(row):
                    if name=="derive":
                        continue
                    raise ValueError("Trade live không khớp payload đã ghi.")
                trades[key].append(Event(row["receive_ts_ns"],"trade",row,item["sha256"]))
            else:
                k={"futures_state":"futures","option_chain":"options","instruments":"instrument"}[table]
                if k=="instrument" and metadata["market_type"]!="dated_future":
                    continue
                if not row.get("receive_ts_ns") or (k!="instrument" and not audit.derivative_matches(row,table)):
                    continue
                if k=="options":
                    terms=("base","quote","settle","quantity_unit","contract_multiplier","underlying_reference")
                    row={**row,"option_terms":{k:metadata.get(k) for k in terms}}
                label=f"context-{name}-{metadata['symbol']}-{key.split(':')[-1][:8]}"
                scope=contexts.setdefault(label,Scope(label,key,name,"context",LIVE_CLOCK,[],None,metadata))
                scope.events.append(Event(row["receive_ts_ns"],k,row,item["sha256"]))
            total+=1
            if total>750_000:
                raise ValueError("Dataset vượt giới hạn 750.000 dòng mỗi lượt; chọn cửa sổ UTC hoặc venue.")
    result=list(contexts.values())
    for (key,day),events in sorted(history.items()):
        v,m,s=instrument_parts(key)
        events=clean_events(events)
        caps={"bars"} if any(e.kind=="bar" for e in events) else set()
        if any(e.kind=="trade" for e in events):
            caps|={"trades","signed_trades"}
        name=f"archive-{v}-{m}-{day}-{key.split(':')[-1][:8]}"
        result.append(Scope(name,key,v,day,ARCHIVE_CLOCK,events,MINUTE,audit.metadata[key][0],caps))
    books=[]
    consumed=defaultdict(set)
    for conn,(env,parent) in sorted(book_connections.items()):
        key=env["instrument_key"]
        v,m,s=instrument_parts(key)
        meta=audit.metadata[key][0]
        session={"id":env["source_id"],"run_id":env["run_id"],"connection_id":conn,"instrument_key":key}
        if v=="binance":
            matches=[]
            for (run,source,other),chunks in audit.streams.items():
                if run==env["run_id"] and source==env["source_id"] and other!=conn:
                    matches.extend((other,h) for _,h in sorted(set(chunks)) if (
                        audit.chunk(h)[0][0]["channel"]=="snapshot" and audit.chunk(h)[0][0]["instrument_key"]==key))
            if len(matches)!=1:
                continue
            session["snapshot_artifact"]={"chunk":matches[0][1],"connection_id":matches[0][0]}
        events=list(book_events(audit,session,parent))
        if not events or not any(e.row["state"]=="VALID_REPLAY" for e in events):
            continue
        lo,hi=events[0].time,events[-1].time
        if not selected(key,lo) and not selected(key,hi):
            continue
        stream=clean_events([e for e in trades[key] if lo<=e.time<=hi])
        consumed[key].update(e.raw for e in stream)
        ready_bars=[e for e in bars[key] if lo<=e.time<=hi]
        cap={"bbo","l2_snapshot","l2_delta"}
        if stream:
            cap|={"trades","signed_trades"}
        if ready_bars:
            cap.add("bars")
        label=f"live-{v}-{m}-{conn}"
        scope=Scope(label,key,v,conn,LIVE_CLOCK,events+stream+ready_bars,SECOND,meta,cap)
        scope.start_ns=lo
        scope.end_ns=hi
        books.append(scope)
    from .measure import cross_compatible
    for a in books:
        peers=[b for b in books if cross_compatible(a.metadata,b.metadata) and a.start_ns<=b.end_ns and b.start_ns<=a.end_ns]
        if len(peers)==1:
            a.peer=peers[0].name
            a.capabilities.add("cross_venue_quotes")
    result.extend(books)
    for key,entries in trades.items():
        v,m,_=instrument_parts(key)
        by_connection=defaultdict(list)
        for e in entries:
            if e.raw not in consumed[key]:
                by_connection[e.row["connection_id"]].append(e)
        for conn, events in by_connection.items():
            label=f"tape-{v}-{m}-{conn}"
            result.append(Scope(label,key,v,conn,LIVE_CLOCK,clean_events(events),SECOND,audit.metadata[key][0],
                                {"trades","signed_trades"}))
    missing={
        "historical_l2": "BLOCKED_PENDING_HOST_APPROVAL",
        "external_event_reference": "NOT_RUN",
        "liquidations": "SUBSCRIBED_NO_EVENT_OBSERVED" if spec["type"]=="foundation-frozen" else "UNVERIFIED",
        "option_quotes": "PARTIAL_NATIVE_AGE_OR_TRADE",
    }
    if not result:
        raise ValueError("Phạm vi đã chọn không có input có thể replay.")
    return result,{"dataset":dataset,"sha256":source_hash,"type":spec["type"],"tape":tape,"limitations":missing}


def clean_events(events):
    known={}
    for e in sorted(events,key=lambda e:(e.time,e.tie,e.raw or "")):
        if e.kind=="trade":
            r=e.row
            key=("trade",r["native_id_scope"],r["native_trade_id"],r["instrument_key"],r["aggregation"])
            previous=known.get(key)
            if previous is not None:
                list(unique_trade_rows([previous.row,r],max_trades=2))
                continue
        else:
            key=(e.kind,e.row["event_ts_ns"],e.row["instrument_key"])
            if key in known:
                continue
        known[key]=e
    trades=[e for e in known.values() if e.kind=="trade"]
    if len({(e.row["native_id_scope"],e.row["aggregation"],e.row["native_quantity_unit"]) for e in trades})>1:
        raise ValueError("Phạm vi có tape, namespace hoặc đơn vị không tương thích.")
    return list(known.values())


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
