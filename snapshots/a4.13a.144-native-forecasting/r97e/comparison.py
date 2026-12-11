"""R97E: matched offline shadow-ledger comparison; no order or account API."""
import argparse
import bisect
import collections
import datetime as dt
import hashlib
import json
import math
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from r88_trend_oracle import Warning, eligibility, timestamp
from r84_timestral5m_adapter import MODEL_SHA256

STATES=('STABLE','WEAKENING','REVERSAL_WARNING','SIDEWAYS','UNKNOWN')
SLEEVES=('LONG_A','LONG_B','SHORT_A','SHORT_B')
ARMS=('technical','availability_control','oracle')
UTC=dt.timezone.utc

def require(ok,message):
    if not ok: raise ValueError(message)

def ms(t):
    return (t-dt.datetime(1970,1,1,tzinfo=UTC))//dt.timedelta(milliseconds=1)

def number(x): return type(x) in (int,float) and math.isfinite(x)

def pin(path,expected):
    raw=Path(path).read_bytes();require(hashlib.sha256(raw).hexdigest()==expected,'artifact digest mismatch');return json.loads(raw)

def validate(shadow,oracle):
    require(shadow['kind']=='R97D_SHADOW1' and oracle['kind']=='R97_ORACLE_REPLAY1','wrong artifact kind')
    require(shadow.get('live_trading_authorized') is False and oracle.get('live_trading_authorized') is False,'not offline research')
    a,b=shadow['audit'],oracle['audit']
    for key in ('identity','candle_sha256','calendar_sha256','review_sha256'):
        require(key in a and key in b and a[key]==b[key],f'dataset binding mismatch: {key}')
    if a['decision']!='OFFLINE_REPLAY_ELIGIBLE' or b['decision']!='OFFLINE_REPLAY_ELIGIBLE' or shadow['decision']=='HOLD' or oracle['decision']=='HOLD':return None
    require(shadow['decision']=='SHADOW_LEDGER_ONLY' and oracle['decision']=='ORACLE_DIAGNOSTIC_ONLY','unexpected research status')
    require(oracle['model_sha256']==MODEL_SHA256,'unexpected model identity')
    if shadow['unresolved'] or shadow['scoreable'] is not True:return None
    venue,symbol,contract,start,end=a['identity']
    require(type(start) is int and type(end) is int and 0<=start<end,'invalid dataset window')
    cost=shadow['additional_cost_bps'];require(number(cost) and cost>=0,'invalid cost')
    rows=[];ids=set()
    for r in shadow['raw_candidates']:
        ci=r['ci'];s=r['s'];d=r['regime'];sig=r['signal_ms']
        require(type(ci) is int and ci>=0 and ci not in ids and s in SLEEVES and type(d) is int and d in (-1,1),'invalid candidate identity');ids.add(ci)
        direction=1 if s.startswith('LONG') else -1
        require((direction==d)==s.endswith('_B'),'technical regime conflict')
        t,x,f=map(timestamp,(r['t'],r['exit'],r['free']))
        require(type(sig) is int and sig%3600000==0 and start<=sig<ms(t)<=ms(x)<end and f==x+dt.timedelta(milliseconds=1),'invalid candidate lifecycle')
        require(all(number(r[k]) and r[k]>0 for k in ('entry','level','exit_price','planned_risk_bps')),'invalid candidate prices or risk')
        gross=direction*(r['exit_price']/r['entry']-1)*10000
        require(number(r['gross']) and number(r['net_bps']) and math.isclose(r['gross'],gross,rel_tol=1e-10,abs_tol=1e-8) and math.isclose(r['net_bps'],gross-cost,rel_tol=1e-10,abs_tol=1e-8),'return/cost mismatch')
        rows.append((t,x,f,r))
    warns=[];prev=None
    for w in oracle['warnings']:
        at=timestamp(w['at']);d=w['direction'];s=w['state']
        require(start<=ms(at)<=end and ms(at)%3600000==0 and (prev is None or at>prev),'unordered/out-of-window warning')
        require(type(d) is int and d in (-1,0,1) and s in STATES and isinstance(w['reason'],str),'invalid warning')
        require((d==0)==(s=='SIDEWAYS') and (s in ('SIDEWAYS','UNKNOWN') or w.get('h1_available') is True),'inconsistent warning evidence')
        warns.append(Warning(s,d,at,w['reason']));prev=at
    return rows,warns,cost

def choose(rows,warnings,arm):
    require(arm in ARMS,'invalid comparison arm')
    times=[w.at for w in warnings];free=None;accepted=[];decisions=[]
    for t,x,f,r in sorted(rows,key=lambda a:(a[0],abs(a[3]['entry']-a[3]['level']),a[3]['s'],a[3]['ci'])):
        sig=dt.datetime.fromtimestamp(r['signal_ms']/1000,UTC)
        i=bisect.bisect_right(times,sig)-1;w=warnings[i] if i>=0 else None
        factor,reason=eligibility(w,sig,r['regime'],r['s'])
        # Control removes availability/regime conflicts, but never acts on warnings.
        if arm=='technical':factor,reason=1.,'BASE'
        elif arm=='availability_control' and reason in ('REVERSAL_WARNING','WEAKENING','STABLE','CORRECTION_UNCHANGED'):factor,reason=1.,'AVAILABLE'
        if free is not None and t<free:status='BUSY'
        elif factor<=0:status='VETO'
        else:
            status='ACCEPTED';free=f;accepted.append(dict(r,factor=factor))
        decisions.append(dict(ci=r['ci'],status=status,reason=reason,factor=factor,warning_at=w.at.isoformat() if w else None))
    return accepted,decisions

def metrics(rows):
    vals=[r['net_bps']*r['factor'] for r in rows];wins=sum(v for v in vals if v>0);loss=-sum(v for v in vals if v<0)
    eq=peak=dd=0.
    for v in vals:eq+=v;peak=max(peak,eq);dd=max(dd,peak-eq)
    exposure=sum(r['factor'] for r in rows)
    return dict(n=len(rows),wins=sum(v>0 for v in vals),losses=sum(v<0 for v in vals),weight_units=exposure,weighted_net_bps=sum(vals),net_bps_per_weight_unit=sum(vals)/exposure if exposure else None,profit_factor=wins/loss if loss else None,closed_trade_drawdown_bps=dd)

def attribution(a,b):
    aa={r['ci']:r for r in a};bb={r['ci']:r for r in b};common=aa.keys()&bb.keys();removed=aa.keys()-bb.keys();added=bb.keys()-aa.keys()
    removed_effect=-sum(aa[i]['net_bps']*aa[i]['factor'] for i in sorted(removed));added_effect=sum(bb[i]['net_bps']*bb[i]['factor'] for i in sorted(added));weight_effect=sum(aa[i]['net_bps']*(bb[i]['factor']-aa[i]['factor']) for i in sorted(common))
    return dict(common=len(common),removed=len(removed),added=len(added),removed_losses=sum(aa[i]['net_bps']<0 for i in removed),removed_wins=sum(aa[i]['net_bps']>0 for i in removed),removed_effect_bps=removed_effect,added_effect_bps=added_effect,reweight_effect_bps=weight_effect,delta_bps=removed_effect+added_effect+weight_effect)

def compare(shadow,oracle):
    data=validate(shadow,oracle)
    result=dict(kind='R97E_COMPARISON1',live_trading_authorized=False,qualification='RESEARCH_ONLY',unit='equal-notional weighted basis points, not account return')
    if data is None:return dict(result,decision='HOLD',reason='DATA_GATE_OR_UNSETTLED_LEDGER')
    rows,warnings,cost=data;accepted={};arms={}
    for arm in ARMS:
        selected,decisions=choose(rows,warnings,arm);accepted[arm]=selected
        arms[arm]=dict(metrics=metrics(selected),by_sleeve={s:metrics([r for r in selected if r['s']==s]) for s in SLEEVES},decisions=decisions)
    return dict(result,decision='COMPARISON_ONLY' if rows else 'NO_CANDIDATES',identity=shadow['audit']['identity'],additional_cost_bps=cost,settled_candidates=len(rows),arms=arms,availability_effect=attribution(accepted['technical'],accepted['availability_control']),warning_effect=attribution(accepted['availability_control'],accepted['oracle']),total_effect=attribution(accepted['technical'],accepted['oracle']))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('shadow','shadow-sha','oracle','oracle-sha','output'):p.add_argument('--'+k,required=True)
    a=p.parse_args();r=compare(pin(a.shadow,a.shadow_sha),pin(a.oracle,a.oracle_sha));r['artifact_sha256']={'shadow':a.shadow_sha,'oracle':a.oracle_sha}
    with Path(a.output).open('x') as f:json.dump(r,f,indent=2,allow_nan=False);f.write('\n')
    print(r['decision']);raise SystemExit(2 if r['decision']=='HOLD' else 0)
