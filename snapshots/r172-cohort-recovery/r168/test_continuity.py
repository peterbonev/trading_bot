import hashlib
import json
import unittest
from r168.continuity import Calendar, scan, MINUTE, TECH_FRAMES
from r167.replay import scan as strict

M=MINUTE;D=1440*M

def cal(parts,end=None):
    start=parts[0][0];end=parts[-1][1] if end is None else end
    raw=json.dumps(dict(kind='R168_CALENDAR1',venue='histdata_generic_ascii_ticks',symbol='EURUSD',start_ms=start,end_ms=end,intervals=[dict(start_ms=a,end_ms=b,state=s,source='CONSTRUCTED_FIXTURE') for a,b,s in parts])).encode()
    return Calendar(raw,hashlib.sha256(raw).hexdigest(),'EURUSD',start,end)


def quotes(parts):
    for a,b,s in parts:
        if s=='OPEN':
            for t in range(a,b,M):
                p=110000000+t//M*1000
                yield t,p,p+2000


def weekly():
    return [(a,b,s) for w in range(12) for a,b,s in ((7*w*D,(7*w+5)*D,'OPEN'),((7*w+5)*D,(7*w+7)*D,'CLOSED'))]+[(84*D,84*D+M,'OPEN')]

class Tests(unittest.TestCase):
    def go(self,parts,rows=None,evaluate=0):
        c=cal(parts);r=scan(quotes(parts) if rows is None else rows,'EURUSD',c.start,evaluate,c.end,c)
        self.assertFalse(r['execution_enabled']);self.assertFalse(r['calendar_independently_reviewed']);self.assertFalse(r['data_qualified']);self.assertEqual(r['admission'],'HOLD');return r
    def test_calendar_partition(self):
        for p in ([(0,M,'OPEN'),(2*M,3*M,'CLOSED')],[(0,2*M,'OPEN'),(M,3*M,'CLOSED')],[(0,M,'BAD')],[(0,M+1,'OPEN')]):
            with self.assertRaises(ValueError):cal(p)
    def test_calendar_hash_identity(self):
        with self.assertRaisesRegex(ValueError,'CALENDAR_DIGEST'):Calendar(b'{}','0'*64,'EURUSD',0,M)
        raw=b'{"kind":"R168_CALENDAR1","venue":"other","symbol":"EURUSD","start_ms":0,"end_ms":60000}'
        with self.assertRaisesRegex(ValueError,'CALENDAR_IDENTITY'):Calendar(raw,hashlib.sha256(raw).hexdigest(),'EURUSD',0,M)
    def test_closed_quote_rejected(self):
        with self.assertRaisesRegex(ValueError,'TICK_DURING_CLOSURE'):self.go([(0,M,'CLOSED')],[(0,1,2)])
    def test_mixed_bar_skipped(self):
        r=self.go([(0,30*M,'OPEN'),(30*M,60*M,'CLOSED'),(60*M,61*M,'OPEN')]);self.assertEqual(r['quality']['H1_MIXED_CLOSED'],1);self.assertEqual(r['technical']['H1_closure_skips'],1);self.assertNotIn('H1_valid_bars',r['technical'])
    def test_open_gap_resets(self):
        p=[(0,51*60*M,'OPEN')];rows=[q for q in quotes(p) if q[0]!=50*60*M-2*M];r=self.go(p,rows);self.assertEqual(r['counts']['OPEN_MISSING'],1);self.assertEqual(r['counts']['unexpected_gap_invalidations'],1);self.assertGreaterEqual(r['technical']['H1_invalidations'],1);self.assertNotIn('H1_regime',r['technical'])
    def test_unknown_resets_even_with_ticks(self):
        p=[(0,60*M,'OPEN'),(60*M,61*M,'UNKNOWN'),(61*M,121*M,'OPEN')];rows=list(quotes(p));rows.insert(60,(60*M,110060000,110062000));r=self.go(p,rows);self.assertEqual(r['counts']['UNKNOWN'],1);self.assertEqual(r['quality']['H1_INVALID'],1);self.assertEqual(r['counts']['unexpected_gap_invalidations'],1)
    def test_mixed_missing_invalid(self):
        p=[(0,30*M,'OPEN'),(30*M,60*M,'CLOSED'),(60*M,61*M,'OPEN')];r=self.go(p,[q for q in quotes(p) if q[0]!=M]);self.assertEqual(r['quality']['H1_INVALID'],1)
    def test_unfinalized_not_filled(self):
        r=self.go([(0,10*M,'OPEN')],[(0,1,2)]);self.assertEqual(r['counts']['unfinalized_minutes'],10);self.assertFalse(r['quality'])
    def test_duplicate_order(self):
        p=[(0,2*M,'OPEN')];q=[(0,1,2),(0,2,3),(M,3,4)];a=self.go(p,q);b=self.go(p,[q[1],q[0],q[2]]);self.assertEqual(a['counts']['duplicate_timestamps'],1);self.assertNotEqual(a['candle_sha256'],b['candle_sha256'])
    def test_closed_warmup_and_strict_control(self):
        p=weekly();r=self.go(p);old=strict(quotes(p),'EURUSD',0,0,p[-1][1]);self.assertEqual(r['technical']['D1_valid_bars'],60);self.assertEqual(r['technical']['D1_regime'],11);self.assertEqual(r['technical']['H4_valid_bars'],360);self.assertEqual(r['technical']['H4_regime'],311);self.assertNotIn('D1_regime',old['technical_readiness']);self.assertNotIn('H4_regime',old['technical_readiness']);self.assertEqual(r['technical']['D1_closure_skips'],24)
    def test_missing_after_closure(self):
        p=[(0,24*D,'OPEN'),(24*D,26*D,'CLOSED'),(26*D,54*D,'OPEN')];rows=(q for q in quotes(p) if q[0]!=26*D+M);r=self.go(p,rows);self.assertNotIn('D1_regime',r['technical']);self.assertGreaterEqual(r['technical']['D1_invalidations'],1)
    def test_eval_counts_and_repeat(self):
        p=[(0,60*M,'OPEN'),(60*M,120*M,'CLOSED'),(120*M,121*M,'OPEN')];a=self.go(p,evaluate=60*M);self.assertEqual(a['counts']['eval_CLOSED'],60);self.assertEqual(a,self.go(p,evaluate=60*M))

    def test_feature_not_carried_across_closed_slot(self):
        from r168.continuity import Technical
        tech=Technical()
        def bar(t,quality):return dict(frame='H1',end_ms=t,observed_at_ms=t,quality=quality,mid2=[220000000]*4,mid2_scale=200000000)
        tech.push([bar(60*M,'FULL_OPEN')]);self.assertEqual(tech.ind['H1'].n,1);self.assertTrue(tech.features['H1'])
        tech.push([bar(120*M,'CLOSED')]);self.assertEqual(tech.ind['H1'].n,1);self.assertFalse(tech.features['H1'])
        tech.push([bar(180*M,'FULL_OPEN')]);self.assertEqual(tech.ind['H1'].n,2);self.assertEqual(tech.ind['H1'].last.at,180*M);self.assertIsNone(tech.ind['H1'].last.momentum)
    def test_contiguous_indicator_parity(self):
        from r168.continuity import Technical
        from r147.events import Technical as Original
        a=Technical();b=Original()
        for i in range(1,81):
            at=i*60*M;p=220000000+i*20000
            r=dict(frame='H1',start_ms=at-60*M,end_ms=at,available_at_ms=at,observed_at_ms=at,quality='FULL_OPEN',mid2=[p,p+1000,p-1000,p],mid2_scale=200000000,full_window=True,all_minutes_mid_observed=True)
            self.assertEqual(a.push([r]),b.push([r]));self.assertEqual(a.features['H1'],b.features['H1'])

if __name__=='__main__':unittest.main(verbosity=2)
