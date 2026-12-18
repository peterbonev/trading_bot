"""Offline independent Engle-Granger admission audit; no training or final-test access."""
import json
from pathlib import Path
import numpy as np
from statsmodels.tsa.stattools import adfuller, coint

BASE = Path("research/nn4b_pair_h1_v1")
WINDOWS = (30,60,120,240)
def audit(a,b):
    if len(a)!=len(b) or any(x[0]!=y[0] for x,y in zip(a,b)):
        raise ValueError("pair alignment")
    x=np.log(np.asarray(a,dtype=float)[:,4]); y=np.log(np.asarray(b,dtype=float)[:,4])
    result=[]
    for i in range(402,len(x)-24):
        for n in WINDOWS:
            xx=x[i-n:i]; yy=y[i-n:i]
            row={"origin":int(a[i][0])+3600000,"n":n,"qualified":False}
            try:
                # Model estimation excludes the signal bar i and all future data.
                level=[adfuller(z,regression="c",autolag="AIC")[1] for z in (xx,yy)]
                diff=[adfuller(np.diff(z),regression="c",autolag="AIC")[1] for z in (xx,yy)]
                stat,p,crit=coint(xx,yy,trend="c",autolag="aic")
                beta,alpha=np.polyfit(yy,xx,1)
                res=xx-alpha-beta*yy
                k,intercept=np.polyfit(res[:-1],res[1:],1)
                hl=float(-np.log(2)/np.log(k)) if 0<k<1 else None
                scale=float(np.std(res))
                if not all(np.isfinite([stat,p,beta,alpha,scale])) or scale<=0: raise ValueError("degenerate")
                row.update(level_p=level,difference_p=diff,coint_stat=float(stat),coint_p=float(p),beta=float(beta),half_life=hl,
                    z=float((x[i]-alpha-beta*y[i]-np.mean(res))/scale))
                row["qualified"]=bool(all(v>=.05 for v in level) and all(v<.05 for v in diff) and p<.05/len(WINDOWS) and beta>0 and hl is not None and 1<=hl<=n/2)
            except (ValueError,np.linalg.LinAlgError,ZeroDivisionError):
                row["reason"]="invalid_or_degenerate"
            result.append(row)
    return result

if __name__=="__main__":
    for fold in ("train","validation"):
        p=BASE/fold
        rows=audit(json.loads((p/"XAUUSDT.json").read_text()),json.loads((p/"XAGUSDT.json").read_text()))
        print(json.dumps({"fold":fold,"tests":len(rows),"qualified":sum(r["qualified"] for r in rows)}))
        # Deliberately do not publish or fit automatically.
