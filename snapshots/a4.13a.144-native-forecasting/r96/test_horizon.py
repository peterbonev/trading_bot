import json,tempfile,unittest,hashlib,sys
from pathlib import Path
from coverage_gate import audit,sha,M,DAY,FRAMES
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'r95'))
from candles import candles

class Horizon(unittest.TestCase):
    def test_120_days_synthetic_review(self):
        # Artificial weekday-like schedule: first 23h of each of five days open.
        # This is NOT a real broker calendar or an authenticated review.
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);end=120*DAY
            ident=dict(venue='pepperstone_demo',symbol='XAUUSD',contract='synthetic',start_ms=0,end_ms=end)
            head=dict(kind='R95_CANDLES1',**ident,span_ms=DAY,max_age_ms=1000,paired=False,market_coverage_verified=False,frame_alignment='UTC',price_scale=100000)
            def opened(t):return t//DAY%7<5 and t%DAY<23*60*M
            def ticks(price):return ((t,price,-1) for t in range(0,end,M) if opened(t))
            c=p/'candles.jsonl';h=hashlib.sha256();counts=dict.fromkeys(FRAMES,0)
            with c.open('wb') as f:
                def write(x):
                    raw=(json.dumps(x,separators=(',',':'))+'\n').encode();h.update(raw);f.write(raw)
                write(head)
                for r in candles(ticks(100),ticks(102),0,end,1000,100000):counts[r['frame']]+=1;write(r)
                f.write((json.dumps(dict(kind='END',counts=counts,content_sha256=h.hexdigest()))+'\n').encode())
            intervals=[]
            for i in range(120):
                a=i*DAY;b=a+DAY
                if opened(a):intervals.append(dict(start_ms=a,end_ms=b-60*M,state='OPEN',source='SYNTHETIC'));a=b-60*M
                intervals.append(dict(start_ms=a,end_ms=b,state='CLOSED',source='SYNTHETIC'))
            cal=p/'calendar.json';cal.write_text(json.dumps(dict(kind='R96_CALENDAR1',**ident,intervals=intervals)));cs=sha(cal.read_bytes())
            r=audit(c,cal,cs);self.assertEqual(sum(r['counts'].values()),222600);self.assertEqual(r['reasons'],['INDEPENDENT_REVIEW_MISSING'])
            review=p/'review.json';review.write_text(json.dumps(dict(kind='R96_REVIEW1',**ident,candle_sha256=r['candle_sha256'],calendar_sha256=cs,authenticated_demo_provenance=True,contract_units_reviewed=True,calendar_reviewed=True,sampling_policy_reviewed=True,page_lineage_reviewed=True)))
            r=audit(c,cal,cs,review,sha(review.read_bytes()));self.assertEqual(r['decision'],'OFFLINE_REPLAY_ELIGIBLE');self.assertFalse(r['live_trading_authorized'])
            print('SYNTHETIC_120D',r['counts'],r['quality_minutes'],'bytes',c.stat().st_size)

if __name__=='__main__':unittest.main()
