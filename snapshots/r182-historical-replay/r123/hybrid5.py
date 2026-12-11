"""Controlled R122 five-period forecast horizon substitution, no policy edits."""
import sys,json,os
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import r122.hybrid as hybrid
from r119.switch import LongTimestral
from r115.diagnostic import P
class FivePeriodModel(LongTimestral):
 def predict(self,x,horizon):
  # R122 uses one older forecast and one further older forecast for revision.
  # Seven output slots supply five strictly future prices at the decision.
  return super().predict(x,7)
if __name__=='__main__':
 hybrid.HORIZONS=(5,);results=[]
 model=FivePeriodModel(P+'timestral-5m.onnx')
 for s in ('eurusd','xauusd'):
  results.append(hybrid.run(s,model,'expanded'))
  (Path(os.environ['R122_OUTPUT_DIR'])/'results.json').write_text(json.dumps(results,indent=2,allow_nan=False))
