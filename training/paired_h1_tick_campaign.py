"""Bounded Dukascopy hourly tick archive H1 diagnostic; no trading authority.
Use only reviewed public archive windows and request budgets. No automatic retries.
"""
import argparse
import datetime as dt
import json
import time
from pathlib import Path
from urllib.error import HTTPError, URLError

from paired_h1 import MIN_H1, SYMBOLS, UTC, need, tick_pairs, qualify, digest
from anonymous_acquisition import acquire, store
from anonymous_ticks import decode
from calendar_corpus import Calendar

def run(root, symbol, cal, start, end, divisor, max_gap_ms, request_budget, pause,
        *, acquire_fn=acquire, store_fn=store):
    need(symbol in SYMBOLS and type(divisor) is int and divisor>0 and
         type(max_gap_ms) is int and max_gap_ms>0 and
         type(request_budget) is int and MIN_H1<=request_budget<=168 and
         1<=pause<=60 and cal.start<=start<end<=cal.end and
         start%60==end%60==0 and end-start<=14*1440 and
         end<=int(dt.datetime.now(UTC).timestamp())//60, 'reviewed bounded window')
    hours=[h for h in range(start,end,60) if cal.expected(h,h+60)==60]
    need(MIN_H1<=len(hours)<=request_budget,'full H1 count/request budget')
    pairs=[];pins=[];rows=[];stop=None
    for h in hours:
        row=dict(utc_start_minute=h)
        if stop:
            row.update(status='NOT_ATTEMPTED',reason=stop)
            rows.append(row);continue
        if rows:time.sleep(pause)
        stamp=dt.datetime.fromtimestamp(h*60,tz=UTC)
        day=stamp.date().isoformat()
        try:
            url,raw=acquire_fn('dukascopy',symbol,day,hour=stamp.hour)
            receipt=store_fn(root,'dukascopy',symbol,raw,url,
                             dict(start=day,end=day,kind='tick',hour=stamp.hour,
                                  interval='M1',week=1,divisor=divisor))
            pins.append(receipt['sha256'])
            row['raw_sha256']=pins[-1]
            quotes=((t.timestamp_ms,t.bid,t.ask) for t in
                    decode('dukascopy',raw,symbol=symbol,hour_start=stamp,divisor=divisor))
            found=tick_pairs(quotes,cal,h,h+60,max_gap_ms)
            need(len(found)<=1,'hour overflow')
            if found:
                pairs.extend(found)
                row['bid_ohlc']=list(found[0].bid)
                row['ask_ohlc']=list(found[0].ask)
                row['status']='PAIRED'
            else:row['status']='COVERAGE_HOLD'
        except (OSError,ValueError,EOFError) as e:
            row.update(status='ACQUISITION_OR_DECODE_HOLD',
                       error=f'{type(e).__name__}: {str(e)[:300]}')
            # Stop rather than hammer a denied, throttled or unavailable host.
            if isinstance(e,HTTPError) and e.code in (401,403,429,503):
                stop=f'HTTP_{e.code}'
            elif isinstance(e,URLError) and not isinstance(e,HTTPError):
                stop='TRANSPORT_HOLD'
        rows.append(row)
    report=qualify(pairs,cal,start,end,provider='dukascopy',symbol=symbol,
                   lineage='dukascopy',raw_sha256=pins,mode='tick-derived') if pins else None
    cal_bytes=json.dumps(dict(identity=cal.identity,start=cal.start,end=cal.end,
                              sessions=cal.sessions),sort_keys=True,separators=(',',':')).encode()
    return dict(schema='TBH1TICKCAMPAIGN01',provider='dukascopy',symbol=symbol,
                calendar_sha256=digest(cal_bytes),minimum=MIN_H1,
                expected_h1=len(hours),paired_h1=len(pairs),
                attempted=sum(r['status']!='NOT_ATTEMPTED' for r in rows),
                rows=rows,qualification=report,
                status='H1_STRUCTURAL_PASS' if report and report['status']=='H1_STRUCTURAL_PASS' else 'HOLD',
                training_qualified=False,economic_qualified=False,production_qualified=False)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--symbol',required=True,choices=SYMBOLS)
    p.add_argument('--calendar',type=Path,required=True)
    for k in ('start','end','divisor','request-budget'):
        p.add_argument('--'+k,type=int,required=True)
    p.add_argument('--max-gap-ms',type=int,default=60000)
    p.add_argument('--pause',type=float,required=True)
    p.add_argument('--root',default='data/raw')
    p.add_argument('--report',type=Path,required=True)
    p.add_argument('--terms-reviewed',action='store_true')
    a=p.parse_args()
    need(a.terms_reviewed and not a.report.exists(),'review terms and use a new report')
    c=json.loads(a.calendar.read_text());c['sessions']=tuple(map(tuple,c['sessions']))
    report=run(a.root,a.symbol,Calendar(**c),a.start,a.end,a.divisor,a.max_gap_ms,
               a.request_budget,a.pause)
    with a.report.open('x') as f:json.dump(report,f,indent=2)
    print(json.dumps({k:v for k,v in report.items() if k not in ('rows','qualification')},indent=2))
    return 0 if report['status']=='H1_STRUCTURAL_PASS' else 2

if __name__=='__main__':raise SystemExit(main())
