"""Continuous market classifier and paired frozen candidate-plan replay."""
import os,sys,json,collections as C,datetime as dt
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from r115.diagnostic import load,START,END
from r118.minute import bar_closes
from r117.follow import SPLIT
from r122.hybrid import select,account_stress
from r126.recovery import Policy,State,observe,update,flags,STEP
from r127.classifier import classify,admission
ROOT=Path(__file__).resolve().parents[1]
OUT=Path(os.environ.get('R127_OUTPUT_DIR','/tmp/timestral-r127'));OUT.mkdir(parents=True,exist_ok=True)
def ms(t):return int(dt.datetime.fromisoformat(t).timestamp()*1000)
def stream(cl,n,wanted):
    s=State();policy=Policy(calm_bars=n);counts=C.Counter();out={};labels={'development':C.defaultdict(list),'holdout':C.defaultdict(list)}
    for t in range(START-256*STEP,END,STEP):
        x=np.array([cl.get(t-j*STEP,np.nan) for j in range(256,0,-1)],float)
        s=update(s,t,observe(x,policy),policy)
        if t<START:continue
        e=classify(x,s);counts[e.label]+=1
        if t in wanted:out[t]=(s,e)
        if e.label not in ('DATA_UNREADY','NORMAL') and e.direction:
            p='development' if t<SPLIT else 'holdout';bound=SPLIT if t<SPLIT else END
            if t+5*STEP>bound:continue
            y=[cl.get(t+j*STEP) for j in range(5)]
            if None in y:continue
            moves=e.direction*np.log(np.asarray(y)/x[-1])*10000
            # descriptive future labels, never enter decision logic
            labels[p][e.label].append((float(moves[-1]),float(min(moves)),t))
    summary={}
    for p,groups in labels.items():
        summary[p]={}
        for k,v in groups.items():
            a=np.asarray(v);summary[p][k]=dict(n=len(a),terminal_positive=float(np.mean(a[:,0]>0)),terminal_mean_bps=float(np.mean(a[:,0])),terminal_median_bps=float(np.median(a[:,0])),positive_without_2bp_adverse=float(np.mean((a[:,0]>0)&(a[:,1]>=-2))))
            non=a[(a[:,2]//STEP)%5==0]
            summary[p][k]['nonoverlap']=dict(n=len(non),terminal_positive=float(np.mean(non[:,0]>0)) if len(non) else None,terminal_mean_bps=float(np.mean(non[:,0])) if len(non) else None,terminal_median_bps=float(np.median(non[:,0])) if len(non) else None)
    return out,dict(counts),summary
def run(d,r125,r126):
    b,digest=load(d['symbol']);assert digest==d['archive_sha256']==r125['archive_sha256']==r126['archive_sha256']
    cl=bar_closes(b,5);cs={r['ci']:r for r in d['candidates']};wanted={ms(c['at']) for c in cs.values()}
    states={};stats={}
    for n in (3,5):
        st,cnt,lab=stream(cl,n,wanted);states[n]=st;stats[str(n)]=dict(counts=cnt,outcomes=lab)
    result=dict(symbol=d['symbol'],archive_sha256=digest,stream=stats,costs={})
    for cost,cd in d['costs'].items():
        c=float(cost);rows=cd['ledgers']['augmented'];fl={int(k):v for k,v in r125['costs'][cost]['flags'].items()}
        base={r['ci']:cs[r['ci']]['decisions']['5']['both'] for r in rows}
        fs={'baseline':base};reasons={}
        for n in (3,5):
            for mode in ('recovery','relaxed_exception','strict_exception'):
                key=f'{mode}_{n}';f={};why={}
                for i,v in base.items():
                    st,e=states[n].get(ms(cs[i]['at']),(State(),None))
                    if mode=='recovery':
                        blocked=bool(flags(st) or set(fl[i])&{'DATA_INVALID','CHOPPY','UNCONFIRMED_CORRECTION'})
                        f[i]=0. if blocked else v;why[i]='BLOCK' if blocked else 'PASS'
                    elif e is None:f[i]=0.;why[i]='DATA_BLOCK'
                    else:f[i],why[i]=admission(v,st,e,cs[i],fl[i],strict=mode=='strict_exception')
                    assert 0<=f[i]<=v
                fs[key]=f;reasons[key]={str(i):why[i] for i in why if base[i]>0}
        parts={'all':rows,'development':[r for r in rows if ms(r['t'])<SPLIT and ms(r['exit'])<SPLIT],'holdout':[r for r in rows if ms(r['t'])>=SPLIT]}
        results={}
        for p,rr in parts.items():
            runs={}
            for arm,f in fs.items():
                ff={r['ci']:f[r['ci']] for r in rr};v=select(rr,ff,c)
                v['allowed_exceptions']=sum(reasons.get(arm,{}).get(str(i))=='BREAKOUT_EXCEPTION' for i in ff)
                v['selected_exceptions']=sum(reasons.get(arm,{}).get(str(i))=='BREAKOUT_EXCEPTION' for i in v['selected'])
                if p=='all':
                    a=account_stress(rr,ff,c,d['symbol'],d['synthetic_fee_reference_price'])
                    v['account']={k:a[k] for k in ('initial_usd','final_usd','closed_drawdown_usd')}
                runs[arm]=v
            results[p]=runs
        for n in (3,5):
            a=results['all'][f'recovery_{n}'];z=r126['costs'][cost]['parts']['all'][f'recovery_regime_{n}']
            assert a['selected']==z['selected'] and a['weighted_bps']==z['weighted_bps']
        result['costs'][cost]=dict(parts=results,reasons=reasons)
    return result
if __name__=='__main__':
    a,b,c=[json.loads((ROOT/path).read_text()) for path in ('r123/hybrid_results.json','r125/results.json','r126/results.json')]
    result=[]
    for d,e,f in zip(a,b,c):
        assert d['symbol']==e['symbol']==f['symbol']
        result.append(run(d,e,f));print(d['symbol'],'baseline parity PASS',flush=True)
        (OUT/'results.json').write_text(json.dumps(result,indent=2,allow_nan=False))
