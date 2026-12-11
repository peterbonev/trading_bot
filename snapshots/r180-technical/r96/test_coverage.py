import hashlib,json,sys,tempfile,unittest
from pathlib import Path
from coverage_gate import audit,sha,M,DAY
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'r95'))
from candles import candles

class Tests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.p=Path(tmp.name)
        self.h=dict(kind='R95_CANDLES1',venue='pepperstone_demo',symbol='XAUUSD',contract='v1',start_ms=0,end_ms=5*M,span_ms=M,max_age_ms=1000,paired=False,market_coverage_verified=False,frame_alignment='UTC',price_scale=100000)
        self.b=[(i*M,100,-1) for i in range(5)];self.a=[(i*M,102,-1) for i in range(5)]
        self.intervals=[dict(start_ms=0,end_ms=5*M,state='OPEN',source='synthetic')]
    def make(self,mut=None):
        h=self.h;rows=list(candles(self.b,self.a,h['start_ms'],h['end_ms'],1000,100000))
        if mut:mut(rows)
        count={f:sum(r['frame']==f for r in rows) for f in ('M1','M5','M15','H1','H4','D1')}
        data=b''.join((json.dumps(x)+'\n').encode() for x in [h,*rows]);data+=(json.dumps(dict(kind='END',counts=count,content_sha256=sha(data)))+'\n').encode()
        self.c=self.p/'c.jsonl';self.c.write_bytes(data)
        cal=dict(kind='R96_CALENDAR1',**{k:h[k] for k in ('venue','symbol','contract','start_ms','end_ms')},intervals=self.intervals)
        self.cal=self.p/'cal.json';self.cal.write_text(json.dumps(cal));self.cs=sha(self.cal.read_bytes())
    def runaudit(self):return audit(self.c,self.cal,self.cs)
    def test_good_short_still_hold(self):
        self.make();r=self.runaudit();self.assertEqual(r['quality_minutes']['open_good'],5);self.assertEqual(r['decision'],'HOLD');self.assertIn('LESS_THAN_120_CALENDAR_DAYS',r['reasons']);self.assertIn('INDEPENDENT_REVIEW_MISSING',r['reasons'])
    def test_missing_open(self):
        self.b=self.b[:2];self.a=self.a[:2];self.make();r=self.runaudit();self.assertEqual(r['quality_minutes']['open_missing'],3);self.assertEqual(r['longest_bad_open_run_minutes'],3)
    def test_closed(self):
        self.b=self.b[:2];self.a=self.a[:2];self.intervals=[dict(start_ms=0,end_ms=2*M,state='OPEN',source='synthetic'),dict(start_ms=2*M,end_ms=5*M,state='CLOSED',source='synthetic')];self.make();self.assertEqual(self.runaudit()['quality_minutes']['closed'],3)
    def test_closed_events(self):
        self.intervals[0]['state']='CLOSED';self.make();self.assertIn('CLOSED_WITH_EVENTS',self.runaudit()['reasons'])
    def test_unknown(self):
        self.intervals[0]['state']='UNKNOWN';self.make();self.assertIn('UNKNOWN',self.runaudit()['reasons'])
    def test_side_only(self):
        self.a=[];self.make();self.assertEqual(self.runaudit()['quality_minutes']['open_side_only'],5)
    def test_degraded(self):
        self.b.append((4*M+2000,101,-1));self.make();self.assertEqual(self.runaudit()['quality_minutes']['open_degraded'],1)
    def test_calendar_gap(self):
        self.intervals[0]['start_ms']=M;self.make()
        with self.assertRaises(ValueError):self.runaudit()
    def test_calendar_wrong_hash(self):
        self.make();self.cs='0'*64
        with self.assertRaises(ValueError):self.runaudit()
    def test_missing_minute(self):
        self.make(lambda r:r.pop(2))
        with self.assertRaises(ValueError):self.runaudit()
    def test_mutated_higher(self):
        self.make(lambda r:r[-1]['mid2'].__setitem__(1,999))
        with self.assertRaises(ValueError):self.runaudit()
    def test_future_availability(self):
        self.make(lambda r:r[0].__setitem__('available_at_ms',0))
        with self.assertRaises(ValueError):self.runaudit()
    def test_footer(self):
        self.make();self.c.write_bytes(self.c.read_bytes()+b'\n')
        with self.assertRaises(ValueError):self.runaudit()
    def test_review_wrong_binding(self):
        self.make();r=self.p/'review.json';r.write_text(json.dumps(dict(kind='R96_REVIEW1',**{k:self.h[k] for k in ('venue','symbol','contract','start_ms','end_ms')},candle_sha256='0'*64,calendar_sha256=self.cs)))
        with self.assertRaises(ValueError):audit(self.c,self.cal,self.cs,r,sha(r.read_bytes()))
    def test_partial_leading(self):
        self.h['start_ms']=M;self.b=self.b[1:];self.a=self.a[1:];self.intervals[0]['start_ms']=M;self.make();self.assertEqual(self.runaudit()['counts']['M5'],1)

if __name__=='__main__':unittest.main()
