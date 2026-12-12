import unittest
from calendar_corpus import Bar
from multi_provider_economics import (Partition, corpus_set, volatility,
    fit_thresholds, classify, aggregate, pin, FEEDS, ARMS)

class MultiProviderTest(unittest.TestCase):
    def setUp(self):
        self.p=Partition(100,300,500,800,10)
        self.m=[dict(schema='TBMULTICORPUS01',status='STRUCTURAL_PASS',
                     provider=f,lineage=FEEDS[f],symbol='EURUSD',basis='midpoint',
                     source_id=i,instrument_id=1,count=1000,
                     stream_sha256=str(i)*64,partition_sha256=self.p.identity)
                for i,f in enumerate(('dukascopy','fxcm','histdata'),1)]
        self.t=fit_thresholds([(t,t-2,x) for t,x in ((110,.001),(111,.002),(112,.003),
            (113,.004),(114,.005),(115,.006),(116,.007))],
            self.p,self.m[0],window=2,min_samples=3)
    def candidate(self,m,i,origin=530,score=.009):
        return dict(manifest_sha256=pin(m),entry_sequence=i,entry_ms=origin*60000+1,
                    deadline_ms=(origin+2)*60000,origin=origin,deadline=origin+2,
                    dependency=origin-4,vol_dependency=origin-2,volatility=score,
                    threshold_sha256=pin(self.t),replay_config_sha256='a'*64,
                    comparison_policy_sha256='b'*64,segment_sha256='c'*64)
    def result(self,c,net=(1,2,3,4)):
        return dict(manifest_sha256=c['manifest_sha256'],entry_sequence=c['entry_sequence'],
                    candidate_sha256=pin(c),replay_config_sha256=c['replay_config_sha256'],
                    segment_sha256=c['segment_sha256'],complete=True,evidence_complete=True,
                    result=[dict(status=1,net_bps=x,close_ms=c['entry_ms']+1) for x in net])
    def report(self,cs,rs):
        return aggregate(self.m,self.p,{'EURUSD':self.t},cs,rs,min_pairs=1,min_days=1)
    def high_combined(self,r):
        return next(x for x in r['robustness'] if x['regime']=='high' and x['arm']=='combined')
    def test_purge(self):
        self.assertEqual(self.p.assign(510,512,514),'test')
        for args in ((499,511,514),(509,511,514),(290,295,300),(510,515,800)):
            self.assertIsNone(self.p.assign(*args))
        c=self.candidate(self.m[0],1,origin=511)
        with self.assertRaises(ValueError):self.report([c],[])
    def test_volatility_prefix_and_gap(self):
        bars=[Bar(t,1,1+t/10000,1,1) for t in (101,102,103,105,106,107)]
        v=list(volatility(bars,100,110,2))
        self.assertEqual([x[0] for x in v],[102,103,106,107])
        self.assertEqual(v[:2],list(volatility(bars[:3],100,110,2)))
        self.assertEqual(classify(self.t['low'],self.t),'low')
        self.assertEqual(classify(self.t['high'],self.t),'medium')
        self.assertEqual(classify(.009,self.t),'high')
        with self.assertRaises(ValueError):
            fit_thresholds([(510,508,.001)],self.p,self.m[0],window=2,min_samples=3)
    def test_duplicate_corpus(self):
        with self.assertRaises(ValueError):corpus_set(self.m+[self.m[0]],self.p)
        bad=dict(self.m[1],stream_sha256=self.m[0]['stream_sha256'])
        with self.assertRaises(ValueError):corpus_set([self.m[0],bad],self.p)
    def test_positive_and_missing(self):
        cs=[self.candidate(m,1) for m in self.m]
        rs=[self.result(c) for c in cs]
        r=self.report(cs,rs)
        self.assertEqual(self.high_combined(r)['diagnostic'],'POSITIVE_POINT_ESTIMATES')
        self.assertFalse(r['economic_qualified'])
        self.assertEqual(self.high_combined(self.report(cs,rs[::2]))['diagnostic'],'HOLD')
        self.assertEqual(self.high_combined(self.report(cs,[rs[0],self.result(cs[1],(1,2,3,-4)),rs[2]]))['diagnostic'],'HOLD')
        c=next(x for x in self.report(cs,rs[:1])['cells'] if x['provider']=='fxcm' and x['split']=='test' and x['regime']=='high')
        self.assertEqual((c['attempted'],c['complete'],c['missing']),(1,0,1))
        self.assertIsNone(c['arms']['combined']['mean_bps'])
    def test_evidence_and_native_identity(self):
        c=self.candidate(self.m[0],1)
        r=self.result(c);r['evidence_complete']=False
        self.assertEqual(self.high_combined(self.report([c],[r]))['diagnostic'],'HOLD')
        with self.assertRaises(ValueError):self.report([c],[r,r])
        r=self.result(c);r['candidate_sha256']='0'*64
        with self.assertRaises(ValueError):self.report([c],[r])
        r=self.result(c);r['result'][0]['status']=2
        with self.assertRaises(ValueError):self.report([c],[r])
    def test_unknown_lineage_not_independent(self):
        cs=[self.candidate(self.m[i],1) for i in (0,2)]
        self.assertEqual(self.high_combined(self.report(cs,[self.result(c) for c in cs]))['diagnostic'],'HOLD')

if __name__=='__main__':unittest.main()
