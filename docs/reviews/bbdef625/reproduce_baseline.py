import hashlib
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from foundation.alignment import BackwardAsOf, closed_minutes
from foundation.book import OrderBook
from foundation.depth import derived_rows
from foundation.raw import RawStore, Record
from foundation.replay import replay_books
from scripts.report_coverage import snapshot,verify_local_artifacts

class Challenges(unittest.TestCase):
    def test_checksum_valid_wrong_content_and_single_leg_count_as_cross_venue(self):
        with TemporaryDirectory() as d:
            p=Path(d,'no_market_data'); p.write_bytes(b'not any market data')
            s={'capabilities':['cross_venue_quotes'],'rest_probes':[],'stream_plans':[],'archive_plans':[]}
            f={'families':[{'id':'fixture','required_capabilities':['cross_venue_quotes'],'optional_capabilities':[],
                             'interpretation_limit':'fixture','caveat':''}]}
            w={'scope':'scope','clock':'local_receive_utc_ns','start_ns':10,'end_ns':21,
               'instrument_keys':['a'],'quality_verified':True}
            obs={'artifact_refs':['wrong'],'record_count':10**9,'real_sample_observed':True,
                 'source_reachable':False,'raw_persisted':True,'schema_normalized':True,'integrity_verified':True,
                 'replay_verified':True,'capability':'cross_venue_quotes','windows':[w]}
            e={'run_id':'fixture','finished_utc':'fixture',
               'artifacts':[{'id':'wrong','path':str(p),'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'records':1}],
               'coverage_scopes':{'scope':{'clock':'local_receive_utc_ns','instrument_keys':['a','b'],
                                           'mode':'sampled_anchor','anchor_timestamps_ns':[11,20]}},
               'coverage_observations':[obs]}
            verify_local_artifacts(e)
            x=snapshot(s,f,e)
            self.assertIn('ACCEPTED_SAMPLE',json.dumps(x))
            self.assertEqual(x['families'][0]['point_in_time_anchors'],2)
    def test_zero_size_deleting_entire_side_produces_valid_bbo(self):
        def frame(num,kind,b,a):
            msg={'topic':'orderbook.50.XAUTUSDT','type':kind,'ts':num,'cts':num,
                 'data':{'s':'XAUTUSDT','u':num,'seq':num,'b':b,'a':a}}
            env={'channel':'ws_raw','instrument_key':'key','connection_id':'ws','ingest_seq':num,
                 'local_receive_ts_ns':num*10**6,'provenance':{'subscription':['orderbook.50.XAUTUSDT']}}
            return str(num),env,json.dumps(msg)
        raw=[frame(10,'snapshot',[['1','2']],[['2','3']]),frame(11,'delta',[['1','0']],[])]
        replay=replay_books(raw,protocol='bybit',symbol='XAUTUSDT',instrument_key='key')
        emitted=[r for name,r in derived_rows(replay,market_type='perpetual',stride=1) if name=='bbo']
        self.assertEqual(len(emitted),2)
        self.assertIsNone(emitted[1]['best_bid'])
        self.assertIsNone(emitted[1]['bid_size'])
        self.assertEqual(emitted[1]['best_ask'],2)
    def test_bybit_regressive_cross_sequence_depends_on_u_only(self):
        b=OrderBook('bybit','XAUTUSDT')
        def msg(kind,u,seq):
            return {'type':kind,'data':{'s':'XAUTUSDT','u':u,'seq':seq,'b':[['1','2']],'a':[['2','1']]}}
        self.assertEqual(b.apply(msg('snapshot',10,100),kind='snapshot').state,'VALID_REPLAY')
        self.assertEqual(b.apply(msg('delta',11,99),kind='delta').state,'VALID_REPLAY')
    def test_asof_does_not_represent_gap_and_candle_caller_owns_symbol(self):
        quote={'instrument_key':'x','clock':100,'state':'VALID_REPLAY'}
        t=BackwardAsOf([quote],clock='clock',instrument_key='x')
        self.assertIsNone(t.at(99,max_age_ns=500))
        # External stream marker at 101 indicates a break; the API has no marker parameter.
        self.assertEqual(t.at(102,max_age_ns=500),quote)
        raw=[[0,'1','2','1','2','3',59999,'0',2,'0','0','0']]
        row,=closed_minutes(raw,protocol='binance_usdm',symbol='OTHER',raw_ref='bar',
                            instrument_key='unbound',receive_ns=60_000_000_010,safety_ns=10)
        self.assertEqual(row['instrument_key'],'unbound')
    def test_failed_insert_can_leave_hash_file_that_iteration_misses(self):
        with TemporaryDirectory() as d:
            store=RawStore(d,namespace='synthetic',quota_bytes=2**20,chunk_bytes=2**16,
                           permission_status='fixture',retention_policy='temporary')
            rec=Record('fixture','fixture','fixture','ws_raw','x',0,1,b'{}',{}, {})
            with sqlite3.connect(store.database) as db:
                db.execute("CREATE TRIGGER fail BEFORE INSERT ON chunks BEGIN SELECT RAISE(ABORT, 'test'); END")
            with self.assertRaises(sqlite3.IntegrityError):
                store.append([rec],code_revision='fixture')
            self.assertEqual(len(list(store.root.glob('*.jsonl.gz'))),1)
            self.assertEqual(list(store.iter_stream('fixture','fixture','fixture')),[])
            with sqlite3.connect(store.database) as db:db.execute('DROP TRIGGER fail')
            store.append([rec],code_revision='fixture')
            self.assertEqual(len(list(store.iter_stream('fixture','fixture','fixture'))),1)
    def test_idempotent_normalized_write_can_exceed_quota_during_staging(self):
        import os
        with TemporaryDirectory() as d:
            store=RawStore(d,namespace='synthetic',quota_bytes=2**20,chunk_bytes=2**16,
                           permission_status='fixture',retention_policy='temporary')
            path=store.root.parent/'normalized'/'p.parquet'
            path.parent.mkdir()
            payload=b'x'*50000
            store.publish_normalized(path,payload)
            store.quota_bytes=sum(p.stat().st_size for p in store.root.parent.rglob('*') if p.is_file())
            original=os.link
            def observe(tmp,dst):
                self.assertGreater(sum(p.stat().st_size for p in store.root.parent.rglob('*') if p.is_file()),store.quota_bytes)
                return original(tmp,dst)
            with patch('foundation.raw.os.link',side_effect=observe) as check:
                store.publish_normalized(path,payload)
            check.assert_called_once()
if __name__=='__main__':
    unittest.main(verbosity=2)
