import unittest,os,subprocess
from dataclasses import replace
import numpy as np
from r146.strategy import *
from technical import Feature
from fibonacci import Event, Pivot, Swing, Evidence
from r97d.execution import Context
from r126.recovery import State,Policy,update,observe
AT=60*3600000
def fixture():
    swing=Swing(Pivot(0,-1,1.09),Pivot(3600000,1,1.11))
    e=Event(AT,swing,500,1,'B',1.1)
    f=Feature(AT,1.1,.002,55,.001,.1,30,1,1,1.105,.006,(1,1,1))
    c=Candidate(e,'LONG_B',f)
    tech=Evidence(AT,1,1,55,30,1,(1,1,1),(1,1,1))
    ctx=Context(AT,(1.099,),1.099,1.11,.002,.006,1.1)
    h=1.1*np.exp(np.arange(-255,1)*.00001)
    grid=(1.1,.01,(1.104,1.106,1.11),(1.096,1.094,1.09))
    states={n:dict(grid=grid,observed_grid=grid,direction=1,price=float(h[-1])) for n in (1,5)}
    quant=np.repeat((1.1+np.arange(1,8)*.0001)[:,None],21,axis=1)
    forecasts={n:Forecast(AT-n*60000,AT-2*n*60000,tuple(h[-20:]),quant.copy(),quant.copy()) for n in (1,5)}
    p=Policy(calm_bars=5);rec=State()
    for i in range(5):rec=update(rec,AT-(4-i)*STEP,observe(h,p),p)
    quote=Quote(AT+60000,(1.1,),(1.10002,),True,False,1.1,1.10002)
    return dict(candidate=c,technical=tech,context=ctx,states=states,forecasts=forecasts,history=h,recovery=rec,quote=quote,tick=1000,cost_bps=0.)
class Tests(unittest.TestCase):
    def setUp(self):self.x=fixture()
    def call(self,**changes):return prepare(**dict(self.x,**changes))
    def test_plan_and_native(self):
        plan,why=self.call();self.assertIsNotNone(plan,why);self.assertEqual(plan['factor_bp'],10000)
        self.assertFalse(plan['execution_enabled']);self.assertEqual(plan['stop']%1000,0)
        frame=' '.join(str(plan[k]) for k in ('sleeve','signal_ms','quote_ms','stop','target','factor_bp'))+'\n'
        r=subprocess.run([os.environ['R146_FIXTURE'],os.environ['R146_DICT']],input=frame,text=True,capture_output=True,timeout=10)
        self.assertEqual(r.returncode,0,r.stdout+r.stderr);self.assertIn('SHADOW_FIX_DRAFT 1 1000',r.stdout)
        print('R97_R122_R126_TO_NATIVE_FIX_SHADOW_PASS',flush=True)
    def test_technical(self):self.assertEqual(self.call(technical=replace(self.x['technical'],h4=-1))[1],'TECHNICAL_VETO')
    def test_missing_model(self):self.assertIsNone(self.call(forecasts={})[0])
    def test_future_forecast(self):
        f=dict(self.x['forecasts']);f[5]=replace(f[5],current_origin=AT)
        self.assertIsNone(self.call(forecasts=f)[0])
    def test_recovery(self):self.assertEqual(self.call(recovery=State(at=AT,shock=True))[1],'RECOVERY_VETO')
    def test_quote(self):self.assertEqual(self.call(quote=replace(self.x['quote'],at=AT-1))[1],'QUOTE_VETO')
    def test_pivot(self):
        st={n:dict(g) for n,g in self.x['states'].items()};st[5]['direction']=-1
        self.assertEqual(self.call(states=st)[1],'MODEL_OR_FIB_VETO')
    def test_model_reduction(self):
        f=dict(self.x['forecasts']);down=np.repeat((1.1-np.arange(1,8)*.0001)[:,None],21,axis=1)
        f[1]=replace(f[1],current=down,prior=down)
        plan,why=self.call(forecasts=f);self.assertIsNotNone(plan,why);self.assertEqual(plan['factor_bp'],5000)
    def test_model_veto(self):
        f=dict(self.x['forecasts']);down=np.repeat((1.1-np.arange(1,8)*.002)[:,None],21,axis=1)
        f[5]=replace(f[5],current=down,prior=down)
        self.assertEqual(self.call(forecasts=f)[1],'MODEL_OR_FIB_VETO')
    def test_history(self):
        h=self.x['history'].copy();h[-1]+=1
        self.assertEqual(self.call(history=h)[1],'HISTORY_MISMATCH')
    def test_invalid_quantile(self):
        f=dict(self.x['forecasts']);q=f[1].current.copy();q[0,0]=np.nan;f[1]=replace(f[1],current=q)
        self.assertIsNone(self.call(forecasts=f)[0])
    def test_geometry(self):self.assertEqual(self.call(candidate=replace(self.x['candidate'],feature=replace(self.x['candidate'].feature,bb_mean=2.)))[1],'GEOMETRY_VETO')
if __name__=='__main__':unittest.main(verbosity=2)
