"""Synthetic end-to-end verification across all MT5 venues, metals and frames."""
import json
import tempfile
import unittest
from pathlib import Path
from r108.coverage import M, DAY, plan, collect, calendar, audit as coverage, canonical, sha
from r110.bridge import freeze
from r111.candles import build
from r112.audit import audit

H = 60*M
EXPECTED = dict(M1=1440,M5=288,M15=96,H1=24,H4=6,D1=1)


def row(t, b='100.00', a='100.02', f=6):
    return [t//1000,b,a,'0',0,t,f,'0']


def fixture(root,venue,symbol,start=0,end=DAY):
    p=plan(venue,symbol,'synthetic_r113',start,end,H)
    source=root/'source';binary=root/'binary';candles=root/'candles.jsonl'
    cal_path=root/'calendar.json';cov_path=root/'coverage.json'
    def fetch(a,b):
        if a>=end-H and start==0:raise RuntimeError('synthetic interruption')
        if a==10*H:return []
        out=[]
        for t in range(a,b,M):
            if t==2*M:continue
            if t==M:
                out.extend([row(t,'0','100.02',2),row(t+1,f=2),row(t+2,f=4)])
            else:
                out.extend([row(t),row(t,'100.01','100.03')])
        return out
    if start==0:
        try:collect(source,p,fetch)
        except RuntimeError as e:
            if str(e)!='synthetic interruption':raise
        else:raise AssertionError('missing simulated interruption')
    else:collect(source,p,fetch)
    binding=canonical(dict(kind='R109_BINDING1',plan_sha256=sha(canonical(p)),instrument=dict(digits=2,currency_base=symbol[:3],currency_profit='USD')))
    (source/'binding.json').write_bytes(binding)
    intervals=[dict(start_ms=start,end_ms=10*H,state='OPEN',source='synthetic only'),dict(start_ms=10*H,end_ms=11*H,state='CLOSED',source='synthetic only'),dict(start_ms=11*H,end_ms=end,state='OPEN',source='synthetic only')]
    cal=calendar(p,intervals);raw=canonical(cal);cal_path.write_bytes(raw);cpin=sha(raw)
    raw=canonical(coverage(source,p,cal,cpin));cov_path.write_bytes(raw)
    bpin=freeze(source,binary,sha(binding),cov_path,sha(raw))['manifest_sha256']
    pin=build(binary,bpin,candles)['sha256']
    return binary,bpin,candles,pin,cal_path,cpin,cov_path,1000


class Tests(unittest.TestCase):
    def test_all_venues_and_frames(self):
        for venue in ('dukascopy_mt5_demo','pepperstone_mt5_demo'):
            for symbol in ('XAUUSD','XAGUSD'):
                with self.subTest(venue=venue,symbol=symbol),tempfile.TemporaryDirectory() as d:
                    args=fixture(Path(d),venue,symbol);result=audit(*args)
                    self.assertEqual(result['counts'],EXPECTED)
                    self.assertEqual(result['quality_minutes'],dict(open_good=1318,open_degraded=1,open_empty=1,closed_empty=60,open_missing_page=60))
                    self.assertEqual(result['longest_bad_open_run_minutes'],60)
                    self.assertEqual(result['strategy_admission'],'HOLD')
                    rows=[json.loads(line) for line in args[2].read_bytes().splitlines()]
                    daily=next(r for r in rows if r.get('frame')=='D1')
                    self.assertEqual(daily['mid2'],[20002,20004,20002,20004])
                    self.assertEqual(daily['mid_minutes'],1319)
    def test_mutated_higher_frames_rejected_with_new_pins(self):
        with tempfile.TemporaryDirectory() as d:
            args=list(fixture(Path(d),'dukascopy_mt5_demo','XAUUSD'));path=args[2]
            original=path.read_bytes()
            for frame in ('M5','M15','H1','H4','D1'):
                with self.subTest(frame=frame):
                    rows=[json.loads(x) for x in original.splitlines()]
                    next(r for r in rows if r.get('frame')==frame)['mid2'][1]+=1
                    body=b''.join(canonical(r)+b'\n' for r in rows[:-1]);rows[-1]['content_sha256']=sha(body)
                    raw=body+canonical(rows[-1])+b'\n';path.write_bytes(raw);args[3]=sha(raw)
                    with self.assertRaises(ValueError):audit(*args)
    def test_partial_day(self):
        with tempfile.TemporaryDirectory() as d:
            args=fixture(Path(d),'pepperstone_mt5_demo','XAGUSD',M,DAY+M);result=audit(*args)
            self.assertEqual(result['counts'],EXPECTED)
            rows=[json.loads(line) for line in args[2].read_bytes().splitlines()]
            daily=next(r for r in rows if r.get('frame')=='D1')
            self.assertFalse(daily['full_window']);self.assertEqual(daily['minutes'],1439)
            self.assertEqual(daily['available_at_ms'],DAY)
    def test_late_binary_corruption(self):
        with tempfile.TemporaryDirectory() as d:
            args=fixture(Path(d),'dukascopy_mt5_demo','XAGUSD');(args[0]/'pages'/f'{23*H}-{DAY}.bin').write_bytes(b'bad')
            with self.assertRaises(ValueError):audit(*args)


if __name__=='__main__':unittest.main()
