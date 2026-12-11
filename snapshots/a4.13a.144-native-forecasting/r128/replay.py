"""Full history frozen-grid retest states; R126 entry-policy ablation."""
import sys,json,os,collections as C,datetime as dt
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from r115.diagnostic import load,START,END,P
from r117.follow import SPLIT,context
from r120.compare import ohlc
from r121.pivots import blocks,reference
from r126.recovery import State,Policy as RecoveryPolicy,observe,update,flags,STEP
from r127.classifier import classify
from r128.retest import Episode,advance,restrict
from r119.switch import LongTimestral
from r122.hybrid import select,account_stress
ROOT=Path(__file__).resolve().parents[1]
OUT=Path(os.environ.get('R128_OUTPUT_DIR','/tmp/timestral-r128'));OUT.mkdir(parents=True,exist_ok=True)
def ms(t):return int(dt.datetime.fromisoformat(t).timestamp()*1000)
def stream(cl,rr,n,wanted):
    s=State();e=Episode();p=RecoveryPolicy(calm_bars=n);counts=C.Counter();trans=C.Counter();events=[];out={}
    for t in range(START-256*STEP,END,STEP):
        x=np.array([cl.get(t-j*STEP,np.nan) for j in range(256,0,-1)])
        s=update(s,t,observe(x,p),p);q=classify(x,s)
        old=e; e=advance(e,t,float(x[-1]),q,reference(rr,t-STEP,STEP,5))
        if t<START:continue
        counts[e.phase]+=1
        if e.phase!=old.phase:
            trans[old.phase+'->'+e.phase]+=1
            if e.phase in ('BREAKOUT','RETEST','CONFIRMED','FAILED'):
                events.append(dict(at=t,phase=e.phase,d=e.direction,tier=e.tier,started=e.started,price=float(x[-1]),boundary=e.boundary))
        if t in wanted:out[t]=(s,e)
    return out,dict(counts),dict(trans),events
def event_scores(events,cl,model):
    eligible=[];xx=[];ys=[]
    for e in events:
        t=e['at'];bound=SPLIT if t<SPLIT else END
        # Same delayed forecast timing as R123/R125, one elapsed step skipped.
        x=context(cl,t-STEP,STEP);y=[cl.get(t+j*STEP) for j in range(5)]
        if x is None or None in y or t+5*STEP>bound:continue
        eligible.append(e);xx.append(x);ys.append(y)
    qs=[]
    for i in range(0,len(xx),16):qs.extend(model.predict(np.asarray(xx[i:i+16]),6)[:,1:6,:])
    out={}
    for part in ('development','holdout'):
        groups=C.defaultdict(list)
        for e,y,q in zip(eligible,ys,qs):
            if (e['at']<SPLIT)!=(part=='development'):continue
            d=e['d'];p=e['price'];move=d*np.log(np.asarray(y)/p)*10000;med=d*np.log(q[:,10]/p)*10000
            groups[e['phase']].append((float(move[-1]),float(min(move)),bool(med[-1]>0 and np.sum(med>0)>=3),e['at']))
        out[part]={}
        for k,g in groups.items():
            a=np.asarray(g);f=a[a[:,2]==1];non=a[(a[:,3]//STEP)%5==0]
            out[part][k]=dict(n=len(a),positive=float(np.mean(a[:,0]>0)),mean_bps=float(np.mean(a[:,0])),median_bps=float(np.median(a[:,0])),forecast_agree_n=len(f),forecast_agree_positive=float(np.mean(f[:,0]>0)) if len(f) else None,forecast_agree_mean_bps=float(np.mean(f[:,0])) if len(f) else None,nonoverlap_n=len(non),nonoverlap_mean_bps=float(np.mean(non[:,0])) if len(non) else None)
    return out,len(xx)
def run(d,r125,r126,model):
    b,digest=load(d['symbol']);assert digest==d['archive_sha256']==r125['archive_sha256']==r126['archive_sha256']
    bars=ohlc(b,5);cl={t:v[3] for t,v in bars.items()};rr=blocks(bars,STEP,5)
    cs={r['ci']:r for r in d['candidates']};wanted={ms(c['at']) for c in cs.values()}
    states={};stats={}
    for n in (3,5):
        st,cnt,trans,ev=stream(cl,rr,n,wanted);states[n]=st
        outcomes,calls=event_scores(ev,cl,model)
        stats[str(n)]=dict(counts=cnt,transitions=trans,events=len(ev),model_contexts=calls,outcomes=outcomes)
    result=dict(symbol=d['symbol'],archive_sha256=digest,stream=stats,costs={})
    for cost,cd in d['costs'].items():
        c=float(cost);rows=cd['ledgers']['augmented'];fl={int(k):v for k,v in r125['costs'][cost]['flags'].items()}
        base={r['ci']:cs[r['ci']]['decisions']['5']['both'] for r in rows};fs={};phases={}
        for n in (3,5):
            f={};stages={}
            for i,v in base.items():
                s,e=states[n].get(ms(cs[i]['at']),(State(),None))
                blocked=bool(flags(s) or set(fl[i])&{'DATA_INVALID','CHOPPY','UNCONFIRMED_CORRECTION'})
                f[i]=0. if blocked else v;stages[i]=e
            fs['recovery_'+str(n)]=f
            for mode in ('wait','strict'):
                fs[mode+'_'+str(n)]={i:restrict(v,stages[i],cs[i]['d'],mode=mode,forecast_adverse='ADVERSE_FORECAST' in fl[i]) for i,v in f.items()}
            phases[str(n)]={str(i):stages[i].phase if stages[i] else 'MISSING' for i,v in f.items() if v>0}
        parts={'all':rows,'development':[r for r in rows if ms(r['t'])<SPLIT and ms(r['exit'])<SPLIT],'holdout':[r for r in rows if ms(r['t'])>=SPLIT]}
        results={}
        for p,rs in parts.items():
            runs={}
            for k,f in fs.items():
                ff={r['ci']:f[r['ci']] for r in rs};v=select(rs,ff,c)
                if p=='all':
                    a=account_stress(rs,ff,c,d['symbol'],d['synthetic_fee_reference_price'])
                    v['account']={k:a[k] for k in ('initial_usd','final_usd','closed_drawdown_usd')}
                runs[k]=v
            results[p]=runs
        for n in (3,5):
            a=results['all']['recovery_'+str(n)];z=r126['costs'][cost]['parts']['all']['recovery_regime_'+str(n)]
            assert a['selected']==z['selected'] and a['weighted_bps']==z['weighted_bps']
        result['costs'][cost]=dict(parts=results,eligible_phases=phases)
    return result
if __name__=='__main__':
    a,b,c=[json.loads((ROOT/path).read_text()) for path in ('r123/hybrid_results.json','r125/results.json','r126/results.json')]
    m=LongTimestral(P+'timestral-5m.onnx');res=[]
    for d,e,f in zip(a,b,c):
        assert d['symbol']==e['symbol']==f['symbol']
        res.append(run(d,e,f,m));print(d['symbol'],'baseline parity PASS',flush=True)
        (OUT/'results.json').write_text(json.dumps(res,indent=2,allow_nan=False))
