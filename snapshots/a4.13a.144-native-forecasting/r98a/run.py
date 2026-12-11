"""Pinned R97D/R97A replay with three independent account arms."""
import argparse
import bisect
import json
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'r97e'),str(ROOT)]
from comparison import validate,pin,eligibility,timestamp,ARMS
from account import replay

def run(shadow,oracle,spec):
    data=validate(shadow,oracle)
    if data is None:return dict(decision='HOLD',live_trading_authorized=False,reason='UPSTREAM_HOLD')
    rows,warnings,_=data;times=[w.at for w in warnings];results={}
    for arm in ARMS:
        factors={}
        for _,_,_,r in rows:
            from datetime import datetime,timezone
            signal=datetime.fromtimestamp(r['signal_ms']/1000,timezone.utc)
            i=bisect.bisect_right(times,signal)-1
            factor,reason=eligibility(warnings[i] if i>=0 else None,signal,r['regime'],r['s'])
            if arm=='technical' or (arm=='availability_control' and reason in ('REVERSAL_WARNING','WEAKENING','STABLE','CORRECTION_UNCHANGED')):factor=1
            factors[r['ci']]=factor
        results[arm]=replay([r for _,_,_,r in rows],factors,spec,shadow['audit']['identity'])
    return dict(decision='ACCOUNT_RESEARCH_ONLY',qualification='HOLD',live_trading_authorized=False,arms=results)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('shadow','shadow-sha','oracle','oracle-sha','spec','spec-sha','output'):p.add_argument('--'+k,required=True)
    a=p.parse_args();r=run(pin(a.shadow,a.shadow_sha),pin(a.oracle,a.oracle_sha),pin(a.spec,a.spec_sha));r['artifact_sha256']={k:getattr(a,k+'_sha') for k in ('shadow','oracle','spec')}
    with Path(a.output).open('x') as f:json.dump(r,f,indent=2,allow_nan=False);f.write('\n')
    print(r['decision'])
