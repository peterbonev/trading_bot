import tempfile
import unittest
from datetime import datetime, timezone
from bigdata_vintages import capture
from external_research_feeds import utc_ms
from macro_volatility_study import prepare,evaluate,pin,context,MINUTE,DAY

def iso(ms):
    return datetime.fromtimestamp(ms/1000,timezone.utc).isoformat(timespec='milliseconds')

class Study(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=self.temp.name
        self.t=utc_ms('2026-01-02T13:00:00Z')
        o=self.t//MINUTE
        self.p=dict(start=o-14400,train_end=o-4320,calibration_end=o-1440,end=o+14400,embargo=60)
        pp=pin(dict(schema='TBPURGED01',**self.p))
        self.m=dict(schema='TBMULTICORPUS01',status='STRUCTURAL_PASS',partition_sha256=pp,
                    start=self.p['start'],end=self.p['end'],symbol='XAUUSDT',provider='binance',basis='midpoint',count=100)
        self.th=dict(schema='TBVOL01',partition_sha256=pp,reference_sha256=pin(self.m),symbol='XAUUSDT',
                     basis='midpoint',fit_end=self.p['train_end'],window=60,low=.001,high=.002)
        self.policy=dict(window_ms=30*MINUTE,max_age_ms=10*MINUTE,max_distance_ms=7*DAY,
                         score_tolerance=.0001,countries=['US'],min_pairs=1,min_days=1)
    def candidate(self,i,t,side='LONG',score=.003):
        o=t//MINUTE
        return dict(manifest_sha256=pin(self.m),entry_sequence=i,entry_ms=t,deadline_ms=t+MINUTE,
                    origin=o,dependency=o-60,deadline=o+1,vol_dependency=o-60,threshold_sha256=pin(self.th),
                    replay_config_sha256='1'*64,segment_sha256='2'*64,comparison_policy_sha256='3'*64,
                    side=side,volatility=score)
    def review(self,t,events,offset=-1000):
        at=t+offset
        h=capture(self.root,{'events':events},iso(at),'bigdata',str(t)+str(offset)+str(len(events)))
        return dict(complete=True,evidence_sha256='4'*64,countries=['US'],start_ms=t-DAY,end_ms=t+DAY,
                    capture_sha256=h,source_id='bigdata',observed_ms=at)
    def event(self,t,actual=None):
        return dict(date=iso(t),country='US',impact='HIGH',name='CPI',actual=actual)
    def plan(self,roster,reviews):
        return prepare(self.m,self.p,self.th,self.policy,roster,reviews,self.root)
    def result(self,c,values):
        return dict(candidate_sha256=pin(c),manifest_sha256=c['manifest_sha256'],entry_sequence=c['entry_sequence'],
                    replay_config_sha256=c['replay_config_sha256'],segment_sha256=c['segment_sha256'],
                    native_receipt_sha256='5'*64,complete=True,evidence_complete=True,
                    result=[dict(status=1,net_bps=v,close_ms=c['deadline_ms']) for v in values])
    def pair(self):
        a,b=self.candidate(1,self.t),self.candidate(2,self.t+DAY)
        return [a,b],{pin(a):self.review(self.t,[]),pin(b):self.review(self.t+DAY,[self.event(self.t+DAY+MINUTE)])}
    def test_pair_and_four_arm(self):
        roster,reviews=self.pair();a,b=roster;plan=self.plan(roster,reviews)
        self.assertEqual(plan['pairs'],[dict(event=pin(b),control=pin(a))])
        report=evaluate(plan,pin(plan),roster,[self.result(a,[1,2,3,4]),self.result(b,[2,4,6,8])])
        c=report['cells'][0]
        self.assertEqual(c['event_minus_control_bps']['combined'],4)
        self.assertEqual(c['relative_to_fixed_bps']['combined'],3)
        self.assertTrue(c['sample_eligible'])
        self.assertFalse(report['economic_qualified'])
    def test_missing_and_changed_plan(self):
        roster,reviews=self.pair();plan=self.plan(roster,reviews)
        r=evaluate(plan,pin(plan),roster,[self.result(roster[0],[1,2,3,4])])['cells'][0]
        self.assertEqual((r['attempted'],r['missing'],r['complete']),(1,1,0))
        self.assertIsNone(r['event_minus_control_bps']['combined'])
        self.assertFalse(r['sample_eligible'])
        with self.assertRaises(ValueError):evaluate(plan,'0'*64,roster,[])
    def test_no_reuse_or_future_controls(self):
        roster,reviews=self.pair()
        for i in (3,4):
            t=self.t+(i-1)*DAY;c=self.candidate(i,t);roster.append(c)
            reviews[pin(c)]=self.review(t,[self.event(t+MINUTE)] if i==3 else [])
        plan=self.plan(roster,reviews)
        self.assertEqual(len(plan['pairs']),1)
        self.assertEqual(plan['unmatched'],[pin(roster[2])])
    def test_context_pending_post_stale_unknown(self):
        t=self.t;w=self.policy['window_ms'];age=self.policy['max_age_ms'];countries=['US']
        self.assertEqual(context(self.root,None,t,w,age,countries),'unknown')
        self.assertEqual(context(self.root,self.review(t,[self.event(t-MINUTE)]),t,w,age,countries),'pending')
        self.assertEqual(context(self.root,self.review(t+DAY,[self.event(t+DAY-MINUTE,1)]),t+DAY,w,age,countries),'post')
        self.assertEqual(context(self.root,self.review(t,[],-age-1),t,w,age,countries),'unknown')
        self.assertEqual(context(self.root,self.review(t,[],1),t,w,age,countries),'unknown')
    def test_scope_and_purge(self):
        roster,reviews=self.pair();roster[0]['dependency']=self.p['calibration_end']-1
        with self.assertRaises(ValueError):self.plan(roster,reviews)
    def test_mismatch_and_duplicate_receipt(self):
        roster,reviews=self.pair();plan=self.plan(roster,reviews)
        r=self.result(roster[0],[1,2,3,4])
        with self.assertRaises(ValueError):evaluate(plan,pin(plan),roster,[r,r])
        r['segment_sha256']='0'*64
        with self.assertRaises(ValueError):evaluate(plan,pin(plan),roster,[r])
    def test_side_isolation(self):
        roster,reviews=self.pair();old=pin(roster[1]);roster[1]['side']='SHORT'
        reviews[pin(roster[1])]=reviews.pop(old)
        plan=self.plan(roster,reviews)
        self.assertEqual(plan['pairs'],[])
        self.assertEqual(len(plan['unmatched']),1)

if __name__=='__main__':unittest.main()
