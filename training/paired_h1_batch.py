"""Run all eligible anonymous H1 acquisition paths sequentially.

Plan JSON: {"cases":[{"provider":"...", "symbol":"...", "calendar":"...",
"start":..., "end":..., ...}]}. Calendar and archive parameters are reviewed
inputs, never fabricated by the runner. No credentials, retry, or trading.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

SYMBOLS=('EURUSD','GBPUSD','XAUUSD','XAGUSD')
UNIVERSE={(p,s) for p in ('dukascopy','histdata','evtradelabs') for s in SYMBOLS}
UNIVERSE.update((p,s) for p in ('fxcm','candl') for s in SYMBOLS[:2])
REQUIRED={'provider','symbol','calendar','start','end'}
OPTIONS={'year','month','week','divisor','stamp_format','max_gap_ms','file','pairs_out'}

def need(ok,msg):
    if not ok:raise ValueError(msg)

def commands(plan,root):
    need(type(plan) is dict and set(plan)=={'cases'} and
         isinstance(plan['cases'],list),'plan schema')
    seen=set();out=[]
    for c in plan['cases']:
        need(type(c) is dict and REQUIRED<=c.keys() and c.keys()<=REQUIRED|OPTIONS,
             'case schema')
        key=(c['provider'],c['symbol'])
        need(key in UNIVERSE and key not in seen,'unexpected/duplicate provider instrument')
        seen.add(key)
        need(type(c['start']) is int and type(c['end']) is int and
             0<c['start']<c['end'] and c['start']%60==c['end']%60==0 and
             isinstance(c['calendar'],str) and c['calendar'],'reviewed calendar/window')
        need('file' not in c,'anonymous campaign requires actual network acquisition')
        needed={'dukascopy':{'year','month','divisor'},'histdata':{'year','month'},
                'evtradelabs':{'year'},'fxcm':{'year','week','stamp_format'},
                'candl':set()}[key[0]]
        need(needed<=c.keys(),'missing provider archive parameters')
        cmd=[sys.executable,str(Path(__file__).with_name('paired_h1.py')),key[0],
             '--symbol',key[1],'--root',str(root),'--terms-reviewed']
        for k in sorted(c.keys()-{'provider','symbol'}):
            value=c[k]
            need(type(value) in (str,int) and str(value) and
                 not str(value).startswith('--'),'invalid case parameter')
            cmd.extend(['--'+k.replace('_','-'),str(value)])
        out.append((key,cmd))
    need(seen==UNIVERSE,'plan must cover all 16 candidate combinations')
    return out

def run(plan,root):
    results=[]
    for key,cmd in commands(plan,root):
        row=dict(provider=key[0],symbol=key[1])
        try:
            r=subprocess.run(cmd,capture_output=True,text=True,timeout=240)
            if r.returncode in (0,2):
                v=json.loads(r.stdout)
                need(v['schema']=='TBH1PAIRED01' and (v['provider'],v['symbol'])==key
                     and v['minimum']==101 and v['execution_qualified'] is False,
                     'unexpected H1 report')
                row.update(report=v,status=v['status'])
            else:
                row.update(status='ACQUISITION_OR_DECODE_HOLD',
                           error=r.stderr[-2000:] or 'nonzero exit')
        except (ValueError,KeyError,OSError,subprocess.TimeoutExpired) as e:
            row.update(status='ACQUISITION_OR_DECODE_HOLD',error=str(e)[:2000])
        results.append(row)
    return dict(schema='TBH1BATCH01',attempted=len(results),results=results,
                structural_pass=sum(r['status']=='H1_STRUCTURAL_PASS' for r in results),
                count_pass=sum(r.get('report',{}).get('paired_h1',0)>=101 for r in results),
                training_qualified=False,economic_qualified=False,production_qualified=False)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--root',default='data/raw')
    p.add_argument('--report',type=Path,required=True)
    p.add_argument('--terms-reviewed',action='store_true')
    a=p.parse_args()
    need(a.terms_reviewed,'review every provider license, limits, and calendar first')
    need(not a.report.exists(),'report already exists')
    report=run(json.loads(a.plan.read_text()),a.root)
    with a.report.open('x') as f:json.dump(report,f,indent=2)
    print(json.dumps({k:v for k,v in report.items() if k!='results'},indent=2))
    return 0 if report['structural_pass']==report['attempted'] else 2

if __name__=='__main__':raise SystemExit(main())
