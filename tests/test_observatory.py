import json
from dataclasses import replace
from decimal import Decimal as D
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from urllib.error import HTTPError
from urllib.request import urlopen

from observatory.behavior import Episodes, counterevidence, evaluate
from observatory.contracts import MINUTE, SECOND, config
from observatory.data import ARCHIVE_CLOCK, LIVE_CLOCK, synthetic_data
from observatory.measure import (
    Bar, BookAsOf, DepthState, Event, PeerIndex, Scope, cross_compatible, flow_summary, option_context,
    rollup, simulate, top_ofi, values_arrow,
)
from observatory.store import Library, build
from observatory.terminal import markdown, server_for


NOW=1_800_000_000_000_000_000


def book(time, *, state="VALID_REPLAY", kind="delta", epoch="epoch", side=True, jump=0):
    bid,ask=D(10)+jump,D(11)+jump
    row={"instrument_key":"k","input_ready_ts_ns":time,"receive_ts_ns":time,"event_ts_ns":time,
         "publish_ts_ns":time,"stream_epoch":epoch,"kind":kind,"state":state,"reason":"applied",
         "best_bid":bid if side else None,"best_ask":ask,"bid_size":D(2) if side else None,"ask_size":D(3),
         "raw_ref":f"r:{time}","levels":[("bid",bid,D(2)),("ask",ask,D(3))],
         "updates":[("bid",bid,D(2)),("ask",ask,D(3))]}
    return Event(time,"book",row,"test")


def market_state(anchor,*,current=True,epoch="e"):
    groups={g:"VERIFIED_INPUT" for g in ("M01","M02","M03","M08","M09")}
    values={"flow_imbalance":D(".7") if current else D("0"),"flow_persistence":D(".9"),
            "return":D(".003"),"mid":D(11)+(anchor-NOW)/D(MINUTE),
            "near_volume_share":D(".8") if current else D(".1"),"rejection_observed":0,"release":0,
            "relative_range":D(".6") if current else D("1.0"),"compression":int(current),"relative_volume":D(1)}
    return {"scope":"archive-test","venue":"binance","instrument_key":"k","session":"session","scale":"M1",
            "anchor_ns":anchor,"epoch":epoch,"groups":groups,"dimensions":{"quality":"VERIFIED_INPUT","price":"Tăng"},
            "capabilities":{"bars","trades","signed_trades","bbo"},
            "values":values_arrow(values),"raw_refs":["raw:1"],"normalized_refs":["table"],
            "event_ts_ns":anchor,"publish_ts_ns":None,"receive_ts_ns":None,"input_ready_ts_ns":anchor,
            "processing_ts_ns":NOW+12*MINUTE,"available_ts_ns":None,"replay_clock":ARCHIVE_CLOCK}


class FormulaAndClock(unittest.TestCase):
    def test_registry_covers_frozen_ids(self):
        c=config()
        self.assertEqual(set(c["measurements"]),{f"M{i:02}" for i in range(1,13)})
        self.assertEqual(set(c["families"]),set(c["family_contracts"]))
        self.assertEqual(c["family_contracts"]["F09"]["required_capabilities"][-1],"l2_delta")

    def test_ofi_and_taker_sign(self):
        self.assertEqual(top_ofi(book(NOW).row,book(NOW+1,jump=1).row),D(5))
        trades=[Event(NOW,"trade",{"taker_side":"BUY","quantity":D(4)},""),Event(
            NOW+SECOND,"trade",{"taker_side":"SELL","quantity":D(1)},"")]
        out=flow_summary(trades,SECOND*2,D(3))
        self.assertEqual((out["signed_volume"],out["flow_imbalance"],out["trade_intensity"]),(D(3),D(".6"),D(1)))

    def test_bar_rollup_and_missing_minute(self):
        start=NOW//(MINUTE*5)*MINUTE*5
        b=[Bar(start+i*MINUTE,start+(i+1)*MINUTE,D(10),D(12),D(9),D(11),D(i),()) for i in range(5)]
        result=rollup(b,5)
        self.assertEqual((result.high,result.low,result.volume),(D(12),D(9),D(10)))
        self.assertIsNone(rollup([*b[:2],replace(b[2],open_ns=b[2].open_ns+1),*b[3:]],5))
        self.assertEqual(rollup([b[0]],1).volume,D(0))

    def test_gap_epoch_snapshot_and_stale_input(self):
        state=DepthState(config()["parameters"])
        state.advance(book(NOW,kind="snapshot"),"k")
        state.advance(book(NOW+100_000_000),"k")
        self.assertIn("ofi",state.observe(NOW+100_000_000,D(".01"),{})["M04"][0])
        state.advance(book(NOW+200_000_000,side=False),"k")
        self.assertFalse(state.observe(NOW+200_000_000,D(".01"),{}))
        state.advance(book(NOW+3*SECOND,kind="snapshot",epoch="new"),"k")
        self.assertIsNone(state.observe(NOW+3*SECOND,D(".01"),{})["M04"][0]["ofi"])
        self.assertFalse(state.observe(NOW+4*SECOND,D(".01"),{}))

    def test_backward_peer_masks_future_and_incompatible_terms(self):
        scope=Scope("peer","k","b","s",LIVE_CLOCK,[book(NOW),book(NOW+1)],SECOND)
        peer=PeerIndex(scope)
        self.assertIsNone(peer.at(NOW-1))
        self.assertEqual(peer.at(NOW).time,NOW)
        a=dict(venue="x",base="XAUT",quote="USDT",settle="USDT",market_type="perpetual")
        self.assertTrue(cross_compatible(a,{**a,"venue":"y"}))
        self.assertFalse(cross_compatible(a,{**a,"venue":"y","settle":"USDC"}))

    def test_missing_options_keep_quote_age_and_surface_unknown(self):
        e=Event(NOW,"options",{"strike":D(3800),"expiry_ts_ns":NOW+MINUTE,
                              "bid_price":D(1),"ask_price":D(2),"native_quote_ts_ns":None},"test")
        result=option_context([e])
        self.assertEqual(result["observed_strikes"],1)
        self.assertIsNone(result["comparable_surface_strikes"])
        self.assertIsNone(result["comparable_term_expiries"])
        self.assertEqual(evaluate(market_state(NOW))["F08"][0],"BLOCKED_BY_DATA")

    def test_prefix_and_incremental_batch_match_at_same_clock(self):
        original,peer=synthetic_data(12)
        times=sorted(e.time for e in original.events)
        cutoff=times[len(times)//2]
        full=list(simulate(original,peer=peer,processing=128))
        sliced=list(simulate(replace(original,events=[e for e in original.events if e.time<=cutoff],end_ns=cutoff),
                             peer=replace(peer,events=[e for e in peer.events if e.time<=cutoff]),processing=128))
        select=lambda rows:[r for items,states in rows for r in items+states if r["anchor_ns"]<=cutoff]
        self.assertEqual(select(full),select(sliced))
        self.assertTrue(all(r["available_ts_ns"] is None and r["processing_ts_ns"]==128 for r in select(full)))
        self.assertTrue(all(r["receive_ts_ns"] is None or r["receive_ts_ns"]<=r["anchor_ns"] for r in select(full)))

    def test_warmup_and_zero_volume_distinguished_from_missing(self):
        def bar(i,volume=1):
            base=NOW//MINUTE*MINUTE + i*MINUTE
            return Event(base+MINUTE,"bar",{"event_ts_ns":base,"end_ts_ns":base+MINUTE,"is_final":True,
                         "open":D(10),"close":D(11),"high":D(12),"low":D(9),"volume":D(volume),
                         "raw_ref":f"bar:{i}"},"test")
        scope=Scope("archive","k","test","s",ARCHIVE_CLOCK,[bar(0,0),bar(2)],MINUTE)
        measured=[r for records,_ in simulate(scope,processing=1) for r in records]
        p=[r for r in measured if r["group_id"]=="M01"]
        self.assertEqual(len(p),2)
        self.assertEqual(p[0]["values"]["zero_volume"],D(1))
        self.assertEqual(p[1]["quality"],"INSUFFICIENT_HISTORY")
        self.assertIsNone(p[0]["receive_ts_ns"])
        self.assertEqual(len([r for r in measured if r["group_id"]=="M02"]),1)


class BehaviorAndIntegration(unittest.TestCase):
    def test_multilabel_and_no_outcome_in_now_schema(self):
        engine=Episodes("fixture","code")
        engine.step(market_state(NOW))
        self.assertTrue({"F03","F06","F13"}<=set(c["primary_family"] for c in engine.cases))
        self.assertGreater(len(engine.cases[0]["secondary_families"]),0)
        self.assertFalse(engine.outcomes)
        self.assertNotIn("markout",engine.case_now[0]["values"])
        snapshot=dict(engine.cases[0])
        engine.step(market_state(NOW+MINUTE,current=False))
        engine.step(market_state(NOW+2*MINUTE,current=False))
        self.assertIn("INVALIDATION",[e["phase"] for e in engine.transitions])
        self.assertEqual(snapshot,engine.cases[0])
        counter=counterevidence("F03",{"signed_volume":D(3),"mid_displacement":D(-2)})
        self.assertIn("ngược hướng",counter[0])
        self.assertTrue(all(x["observed_ns"]>=NOW+2*MINUTE for x in engine.outcomes))

    def test_episode_gap_censor_and_causal_parent_link(self):
        engine=Episodes("fixture","code")
        engine.step({**market_state(NOW),"scale":"M5"})
        engine.step(market_state(NOW+MINUTE))
        child=next(c for c in engine.cases if c["scale"]=="M1")
        self.assertIsNotNone(child["parent_case_id"])
        engine.step(market_state(NOW+10*MINUTE))
        self.assertIn("CENSORING",[e["phase"] for e in engine.transitions])
        self.assertTrue(all(e["end_ns"] is None for e in engine.transitions if e["phase"]=="CENSORING"))

    def test_fixture_pipeline_case_lineage_and_past_only_similarity(self):
        with TemporaryDirectory() as directory:
            library=Library(build(synthetic_data(17),mode="synthetic",root=directory))
            self.assertEqual(library.manifest["mode"],"synthetic")
            self.assertGreater(library.manifest["artifacts"]["measurements"]["rows"],0)
            cases=library.search(scope="fixture-primary",cursor=2**63-1)
            self.assertTrue(cases)
            selected=cases[0]
            self.assertIsNone(library.detail(selected["case_id"],selected["anchor_ns"]-1))
            detail=library.detail(selected["case_id"],2**63-1)
            self.assertNotIn("outcome",detail)
            self.assertTrue(detail["case"]["raw_refs"])
            self.assertTrue(all(s["observed_ns"]<selected["anchor_ns"] for s in detail["past"]))
            self.assertEqual(detail["similarity"]["reference_cutoff_ns"],selected["anchor_ns"])
            self.assertIn("## Lineage",markdown(detail))
            completed=library.detail(selected["case_id"],2**63-1,outcomes=True)
            self.assertTrue(completed["outcome"])
            self.assertTrue(all(p["observed_ns"]>selected["anchor_ns"] for p in completed["outcome_path"]))
            at_anchor=library.detail(selected["case_id"],selected["anchor_ns"],outcomes=True)
            self.assertEqual(at_anchor["outcome_path"],[])

    def test_http_view_cursor_export_and_reject_invalid_scope(self):
        with TemporaryDirectory() as directory:
            path=build(synthetic_data(12),mode="synthetic",root=directory)
            server=server_for(path,port=0)
            thread=Thread(target=server.serve_forever,daemon=True);thread.start()
            base=f"http://127.0.0.1:{server.server_port}"
            def fetch(path):
                with urlopen(base+path,timeout=5) as result:
                    return result.read()
            try:
                self.assertIn(b"XAUT SNA",fetch("/"))
                self.assertTrue(fetch("/app.js"))
                self.assertTrue(fetch("/style.css"))
                reg=json.loads(fetch("/api/registry"))
                self.assertEqual(len(reg["families"]),18)
                self.assertEqual(json.loads(fetch("/api/health"))["mode"],"synthetic")
                query="/api/cases?scope=fixture-primary"
                self.assertEqual(json.loads(fetch(query+"&cursor=0")),[])
                results=json.loads(fetch(query))
                self.assertTrue(results)
                case=results[0]["case_id"]
                path="/api/cases/"+case
                self.assertIn(b"Lineage",fetch(path+"?format=md"))
                self.assertNotIn("outcome",json.loads(fetch(path)))
                self.assertIn("outcome",json.loads(fetch(path+"?outcome=1")))
                with self.assertRaises(HTTPError) as exc:
                    fetch("/api/series?scope=none")
                self.assertEqual(exc.exception.code,400)
            finally:
                server.shutdown();thread.join(3);server.server_close()

    def test_parquet_integrity_fails_closed(self):
        with TemporaryDirectory() as directory:
            manifest=build(synthetic_data(6),mode="synthetic",root=directory)
            path=Path(manifest).parent/"states.parquet"
            path.write_bytes(path.read_bytes()+b"x")
            with self.assertRaisesRegex(ValueError,"checksum"):
                Library(manifest)
