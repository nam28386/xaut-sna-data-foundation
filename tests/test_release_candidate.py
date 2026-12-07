import contextlib
import gzip
from hashlib import sha256
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import zipfile

import httpx

from foundation.coverage import ArtifactEvidence
from foundation.discovery import discover_binance
from foundation.local_paths import authorized_path, manifest_relative
from foundation.storage_platform import require_storage_platform
from foundation.tardis_l2 import download_sample, replay_tardis, summarize
from foundation.archive import SourceError, daily_url

from observatory.acquisition import bootstrap_plan, import_archive, open_store
from observatory.behavior import Episodes
from observatory.data import real_data, synthetic_data
from observatory.datasets import import_frozen, open_dataset, register_scan
from observatory.scenario import conditional_delta
from observatory.settings import Settings, day_ns
from observatory.store import Library, build
from observatory.terminal import server_for

from datetime import date
from test_observatory import NOW, MINUTE, market_state

DAY=date(2026,12,1)


def fixture_tardis(records, exchange="bybit"):
    base=day_ns(DAY)//1000
    header="exchange,symbol,timestamp,local_timestamp,is_snapshot,side,price,amount\n"
    lines=[f"{exchange},XAUTUSDT,{base+ev},{base+recv},{'true' if ss else 'false'},{side},{p},{q}\n"
           for ev,recv,ss,side,p,q in records]
    return gzip.compress((header+"".join(lines)).encode())


@contextlib.contextmanager
def local_server(paths):
    server=server_for(paths,port=0)
    thread=Thread(target=server.serve_forever,daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        thread.join(3)
        server.server_close()


def get(base,path,headers=None):
    with urlopen(Request(base+path,headers=headers or {}),timeout=6) as response:
        return json.load(response)


class PortableDataset(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory(prefix="xaut release paths ")
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.settings=Settings.load(root=self.root,output="Kết quả offline",authorized=True,retention="fixture scope")

    def make_archive(self):
        store=open_store(self.settings,".")
        native={"symbol":"XAUTUSDT","baseAsset":"XAUT","quoteAsset":"USDT","marginAsset":"USDT",
                "status":"TRADING","contractType":"PERPETUAL","filters":[{"filterType":"PRICE_FILTER","tickSize":"0.01"}]}
        transport=httpx.MockTransport(lambda request:httpx.Response(200,json={"symbols":[native]}))
        with httpx.Client(transport=transport) as client:
            metadata=discover_binance(client,store,market="perpetual",code_revision="fixture")
        self.key=metadata["instruments"][0]["instrument_key"]
        _,name=daily_url(DAY,"perpetual","klines")
        t=day_ns(DAY)//10**6
        p=self.root/(name+".zip")
        with zipfile.ZipFile(p,"w") as z:
            z.writestr(name+".csv",f"{t},10,12,9,11,3,{t+59999},33,1,3,33,0\n")
        sha=sha256(p.read_bytes()).hexdigest()
        checksum=p.with_suffix(".CHECKSUM")
        checksum.write_text(f"{sha}  {p.name}\n",encoding="utf-8")
        return dict(namespace=".",archive_type="klines",day=DAY,instrument=self.key,path=p.name,
                    checksum_file=checksum.name,expected_sha=None,provider_authorized=True)

    def test_windows_and_spaces_remap_and_scope_escape(self):
        p=self.root/"Tên tệp có khoảng trắng"
        p.write_text("ok",encoding="utf-8")
        ref=r"D:\older root\Tên tệp có khoảng trắng"
        self.assertEqual(authorized_path(self.root,ref,recorded_root=r"D:\older root"),p)
        self.assertEqual(manifest_relative("a/b/file.parquet"),Path("a/b/file.parquet"))
        for raw in ("../outside","/etc/passwd",r"C:drive-relative",r"D:\older root\..\escape"):
            with self.assertRaises(ValueError):
                authorized_path(self.root,raw,recorded_root=r"D:\older root")
        link=self.root/"mirror"
        link.symlink_to(p)
        with self.assertRaises(ValueError):
            authorized_path(self.root,"mirror")

    def test_profile_and_native_platform_fail_closed(self):
        with self.assertRaises(RuntimeError):
            require_storage_platform("win32")
        profile=self.root/"config.json"
        profile.write_text(json.dumps({"schema_version":1,"data_root":".","output_dir":"Kết quả offline",
                                       "retention":"archive test","storage_authorized":False}),encoding="utf-8")
        resolved=Settings.load(profile)
        self.assertEqual(resolved.quota_bytes,1<<30)
        self.assertEqual(resolved.output,self.root/"Kết quả offline")
        with self.assertRaises(ValueError):
            resolved.require_real()
        with self.assertRaises(ValueError):
            Settings.load(profile,output="../elsewhere")

    def test_provider_checksum_wrong_source_and_immutable_dataset(self):
        args=self.make_archive()
        with self.assertRaises(ValueError):
            import_archive(self.settings,**{**args,"instrument":self.key.replace("binance:","bybit:")})
        with self.assertRaises(ValueError):
            import_archive(self.settings,**{**args,"checksum_file":None,"expected_sha":"a"*64})
        for _ in range(2):
            self.assertEqual(import_archive(self.settings,**args)["records"],1)
        dest=register_scan(self.settings,"archive-v1")
        self.assertEqual(dest,register_scan(self.settings,"archive-v1"))
        with self.assertRaises(ValueError):
            register_scan(self.settings,"archive-v1",tape="individual")
        scopes,proof=real_data(self.settings,"archive-v1",venue="binance",start_ns=day_ns(DAY))
        self.assertEqual(len(scopes),1)
        self.assertEqual(scopes[0].events[0].row["close"],11)
        output=build(scopes,mode="real",settings=self.settings,dataset=proof)
        self.assertTrue(output.is_relative_to(self.settings.output))
        self.assertTrue(Library(output).manifest["scopes"])

    def test_frozen_manifest_bytes_preserved_on_remap_and_missing_raw(self):
        import_archive(self.settings,**self.make_archive())
        source=register_scan(self.settings,"typed")
        spec=json.loads(source.read_text())
        index=self.root/"typed-index.json"
        old=r"C:\Previously authorized"
        def old_path(rel):
            return old+"\\"+rel.replace("/","\\")
        index.write_text(json.dumps({h:{**r,"path":old_path(r["path"])} for h,r in spec["raw_index"].items()}),encoding="utf-8")
        manifest=self.root/"original manifest.json"
        frozen={"storage":{"root":old,"raw_index":{"path":old_path(index.name),"sha256":sha256(index.read_bytes()).hexdigest(),
                                                "records":len(spec["raw_index"])}},
                "artifacts":[{**row,"path":old_path(row["path"])} for row in spec["artifacts"]]}
        original=json.dumps(frozen,indent=2).encode()
        manifest.write_bytes(original)
        import_frozen(self.settings,"remapped",manifest,expected_sha=sha256(original).hexdigest())
        self.assertEqual(manifest.read_bytes(),original)
        _,audit,_=open_dataset(self.settings,"remapped")
        self.assertIn(self.key,audit.metadata)
        path=self.root/next(iter(spec["raw_index"].values()))["path"]
        path.unlink()
        with self.assertRaises(FileNotFoundError):
            open_dataset(self.settings,"remapped")

    def test_invalid_manifest_reference(self):
        evidence={"storage":{"root":str(self.root)},"artifacts":[]}
        with self.assertRaises(ValueError):
            ArtifactEvidence(evidence,local_index={"x":{"path":"../secret","envelopes":1}})
        self.assertFalse(bootstrap_plan(self.settings,date(2026,10,1),30,"spot",36)["fits"])


class ObservationDiagnostics(unittest.TestCase):
    def test_prefix_cases_parents_and_observed_transitions(self):
        prefix=Episodes("stable","revision")
        extended=Episodes("stable","revision")
        states=[{**market_state(NOW),"scale":"M5"},market_state(NOW+MINUTE),
                market_state(NOW+2*MINUTE),market_state(NOW+3*MINUTE,current=False)]
        for state in states[:3]:
            prefix.step(state)
        prefix.close()
        for state in states:
            extended.step(state)
        cutoff=NOW+2*MINUTE
        self.assertEqual(prefix.case_now,[r for r in extended.case_now if r["observed_ns"]<=cutoff])
        self.assertEqual(prefix.cases,[r for r in extended.cases if r["anchor_ns"]<=cutoff])
        self.assertEqual(prefix.transitions,[r for r in extended.transitions if r["observed_ns"]<=cutoff])
        self.assertTrue(any(r["status"]=="RUN_CENSORED" for r in prefix.outcomes))
        self.assertTrue(any(c["parent_case_id"] for c in prefix.cases))

    def test_now_api_hides_later_episodes_and_mounts_datasets(self):
        with TemporaryDirectory() as path:
            scopes=synthetic_data(25)
            first=build(scopes,mode="synthetic",root=path,end_ns=NOW+13*MINUTE)
            joint=build(scopes,mode="synthetic",root=path)
            with local_server([first,joint]) as base:
                self.assertEqual(len(get(base,"/api/datasets")),2)
                cases=get(base,f"/api/cases?scope=fixture-primary&cursor={NOW+13*MINUTE}")
                self.assertTrue(cases)
                endpoint=f"/api/cases/{cases[0]['case_id']}?cursor={NOW+13*MINUTE}"
                a,b=get(base,endpoint+"&dataset=0"),get(base,endpoint+"&dataset=1")
                self.assertEqual(a["now"],b["now"])
                self.assertEqual(a["transitions"],b["transitions"])
                self.assertNotIn("outcome",a)
                diagnostics=get(base,"/api/diagnostics?scope=fixture-primary&by_scale=1")
                self.assertTrue(any(r["overlap_episodes"]>0 for r in diagnostics["rows"]))
                self.assertNotIn("retrospective",diagnostics)
                self.assertIn("retrospective",get(base,"/api/diagnostics?scope=fixture-primary&outcome=1"))
                with self.assertRaises(HTTPError):
                    get(base,"/api/cases/%2e%2e%2fetc%2fpasswd")
                with self.assertRaises(HTTPError) as exc:
                    get(base,"/api/manifest",headers={"Host":"outside.invalid"})
                self.assertEqual(exc.exception.code,403)
            with self.assertRaises(ValueError):
                server_for(first,"0.0.0.0",0)

    def test_scenario_guarded_and_signed_input_hypothetical(self):
        self.assertEqual(conditional_delta(contracts="-2",gamma="0.4",multiplier="1",shock="5",
                                           underlying_unit="XAUT",gamma_unit="delta_per_xaut_price_point")[
                                               "offsetting_delta_change_xaut"],"4.0")
        with self.assertRaises(ValueError):
            conditional_delta(contracts=1,gamma=1,multiplier=1,shock=1,underlying_unit="",gamma_unit="")


class TardisAdapter(unittest.TestCase):
    def test_snapshot_replace_zero_delete_gap_and_clock_separation(self):
        payload=fixture_tardis([(0,0,True,"bid",10,2),(0,0,True,"ask",11,2),
                                (1,1,False,"bid",10,0),(2,2,True,"bid",9,4),(2,2,True,"ask",12,3),
                                (3,1,False,"ask",13,1),(4,4,False,"bid",9,1)])
        out=list(replay_tardis(payload,"bybit",DAY))
        self.assertEqual([r["state"] for r in out],
                         ["READY_TWO_SIDED","BOOTSTRAP_ONE_SIDED","READY_TWO_SIDED","RECOVERING","RECOVERING"])
        self.assertEqual(out[2]["best_ask"],12)
        self.assertTrue(all(r["receive_ts_ns"] is None and r["sequence"] is None for r in out))
        self.assertGreaterEqual(len(summarize(out)["intervals"]),3)
        with self.assertRaises(ValueError):
            list(replay_tardis(payload,"binance",DAY))
        with self.assertRaises(ValueError):
            list(replay_tardis(payload,"bybit",DAY,compressed_sha="0"*64))

    def test_download_remains_blocked_then_only_fixed_destination(self):
        data=fixture_tardis([(0,0,True,"bid",10,1)])
        calls=[]
        def handler(request):
            calls.append(request.url.host)
            if request.url.host=="datasets.tardis.dev":
                url="https://s3.us-east-1.wasabisys.com/p/bybit/incremental_book_L2/2026/12/01/XAUTUSDT.csv.gz"
                return httpx.Response(302,headers={"Location":url})
            return httpx.Response(200,stream=httpx.ByteStream(data))
        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            with self.assertRaisesRegex(SourceError,"BLOCKED_PENDING_HOST_APPROVAL"):
                download_sample(client,"bybit",DAY)
            self.assertEqual(calls,[])
            self.assertEqual(download_sample(client,"bybit",DAY,destination_authorized=True),data)
        self.assertEqual(calls,["datasets.tardis.dev","s3.us-east-1.wasabisys.com"])
        with httpx.Client(transport=httpx.MockTransport(lambda r:httpx.Response(
                302,headers={"Location":"https://unapproved.invalid/XAUTUSDT.csv.gz"}))) as client:
            with self.assertRaisesRegex(SourceError,"UNEXPECTED_TARDIS_REDIRECT"):
                download_sample(client,"bybit",DAY,destination_authorized=True)
