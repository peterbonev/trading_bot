"""Independent R97C indicator parity reference. Inputs synthetic completed bars only."""
import sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from r97c import technical
from r121.pivot_core import stage
technical.FRAMES.update({'M1':60000,'M5':300000})
rows=json.load(sys.stdin)
out={}
for f,bs in rows.items():
 state=technical.Indicators(f);step=technical.FRAMES[f];features=[]
 for b in bs:
  x=state.push(b['at'],b['o'],b['h'],b['l'],b['c'])
  features.append(dict(at=x.at,close=x.close,atr=x.atr,rsi=x.rsi,macd=x.hist,roc=x.roc,adx=x.adx,di=x.di,regime=x.regime,bbMean=x.bb_mean,bbSd=x.bb_sd,momentum=x.momentum))
 out[f]=features
json.dump(out,sys.stdout,allow_nan=False)
