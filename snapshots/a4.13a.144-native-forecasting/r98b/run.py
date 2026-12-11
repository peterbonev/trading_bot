"""Pinned offline comparison over paired quote JSONL; no broker interface."""
import argparse,bisect,hashlib,json,shutil,sys,tempfile
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'r97e')]
from comparison import validate,pin,eligibility,ARMS
from margin import replay

def ticks(path,identity,candle_sha):
    with Path(path).open() as f:
        h=json.loads(next(f))
        if h.get('kind')!='R98B_PAIRED1' or h.get('identity')!=identity or h.get('candle_sha256')!=candle_sha:raise ValueError('quote header binding')
        for line in f:yield json.loads(line)

def run(shadow,oracle,spec,path):
    data=validate(shadow,oracle)
    if data is None:return dict(decision='HOLD',live_trading_authorized=False,reason='UPSTREAM_HOLD')
    rows,warnings,_=data;times=[w.at for w in warnings];results={};identity=shadow['audit']['identity']
    for arm in ARMS:
        factors={}
        for _,_,_,r in rows:
            signal=datetime.fromtimestamp(r['signal_ms']/1000,timezone.utc);i=bisect.bisect_right(times,signal)-1
            factor,reason=eligibility(warnings[i] if i>=0 else None,signal,r['regime'],r['s'])
            if arm=='technical' or (arm=='availability_control' and reason in ('REVERSAL_WARNING','WEAKENING','STABLE','CORRECTION_UNCHANGED')):factor=1
            factors[r['ci']]=factor
        results[arm]=replay([r for _,_,_,r in rows],factors,spec,identity,ticks(path,identity,shadow['audit']['candle_sha256']))
    return dict(decision='HOLD' if any(r['decision']=='HOLD' for r in results.values()) else 'ACCOUNT_STRESS_ONLY' if any(r['settled'] for r in results.values()) else 'NO_FEASIBLE_TRADES',qualification='HOLD',live_trading_authorized=False,arms=results)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('shadow','shadow-sha','oracle','oracle-sha','spec','spec-sha','quotes','quotes-sha','output'):p.add_argument('--'+k,required=True)
    a=p.parse_args()
    with tempfile.TemporaryDirectory() as d:
        snapshot=Path(d)/'quotes.jsonl';shutil.copyfile(a.quotes,snapshot)
        with snapshot.open('rb') as f:
            if hashlib.file_digest(f,'sha256').hexdigest()!=a.quotes_sha:raise ValueError('quote digest mismatch')
        r=run(pin(a.shadow,a.shadow_sha),pin(a.oracle,a.oracle_sha),pin(a.spec,a.spec_sha),snapshot)
    r['artifact_sha256']={k:getattr(a,k+'_sha') for k in ('shadow','oracle','spec','quotes')}
    with Path(a.output).open('x') as f:json.dump(r,f,indent=2,allow_nan=False);f.write('\n')
    print(r['decision']);raise SystemExit(2 if r['decision']=='HOLD' else 0)
