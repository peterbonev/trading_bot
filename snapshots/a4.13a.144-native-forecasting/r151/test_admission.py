import os,unittest,time
from collections import OrderedDict
from dataclasses import replace
from r151.admission import Grid,Evidence,Admission,decide,M
from r150.scheduler import Scheduler
from r150.worker import Worker,monotonic_ms
from r150.test_worker import wait
from r146.test_strategy import fixture,AT
from r97d.execution import Candidate
from events import Quote
from r149.service import Consumer
from r122.hybrid import grid_state

class Cache:
    def __init__(self):self.completed={};self.held=False
    def reset(self,e):self.completed.clear()
    def drain(self):pass

def sample():
    x=fixture();s=Scheduler(Cache());s.reset(1)
    for n in (1,5):
        h=x['history'];s.history[('EUR/USD',n)]=OrderedDict((AT-(255-i)*n*M,float(v)) for i,v in enumerate(h))
        f=x['forecasts'][n]
        for origin,q in ((f.current_origin,f.current),(f.prior_origin,f.prior)):
            s.worker.completed[(1,'EUR/USD',n,origin)]=(q,100,101,origin,0,1)
    q=Quote(1,1,'EUR/USD',AT+M,110000000,110002000)
    inp={k:x[k] for k in ('context','states','history','recovery')}
    return x,s,q,inp

class Tests(unittest.TestCase):
    def test_grid_parity(self):
        for n in (1,5):
            step=n*M
            bars={}
            for i in range(250):
                if i in (38,39,89,123):continue
                v=1.1+(i%36-18)*.0001+(i//36)*.00005
                bars[i*step]=(v,v+.0002,v-.0002,v)
            ref,flips=grid_state(bars,step,[t+step for t in bars])
            g=Grid(n)
            for t,b in bars.items():self.assertEqual(g.push(t,b),ref[t+step])
            self.assertEqual(g.flips,flips)
    def test_admit(self):
        x,s,q,inp=sample();p,why=decide(s,1,q.symbol,x['candidate'],x['technical'],inp,q,102,1000,0.)
        self.assertIsNotNone(p,why);self.assertEqual(p['factor_bp'],10000);self.assertFalse(p['execution_enabled'])
    def test_late(self):
        x,s,q,inp=sample();self.assertEqual(decide(s,1,q.symbol,x['candidate'],x['technical'],inp,q,100,1000,0.)[1],'FORECAST_UNAVAILABLE')
    def test_missing(self):
        x,s,q,inp=sample();s.worker.completed.clear();self.assertEqual(decide(s,1,q.symbol,x['candidate'],x['technical'],inp,q,102,1000,0.)[1],'FORECAST_UNAVAILABLE')
    def test_epoch(self):
        x,s,q,inp=sample();self.assertEqual(decide(s,2,q.symbol,x['candidate'],x['technical'],inp,q,102,1000,0.)[1],'EPOCH_VETO')
    def test_expired(self):
        x,s,q,inp=sample();self.assertEqual(decide(s,1,q.symbol,x['candidate'],x['technical'],inp,replace(q,at=q.at+1),102,1000,0.)[1],'QUOTE_VETO')
    def test_structure(self):
        x,s,q,inp=sample();self.assertEqual(decide(s,1,q.symbol,x['candidate'],x['technical'],None,q,102,1000,0.)[1],'STRUCTURE_UNAVAILABLE')
    def test_recovery_gap(self):
        e=Evidence()
        for i in range(1,260):
            t=i*5*M;v=220000000+i*200
            r=dict(frame='M5',end_ms=t,start_ms=t-5*M,full_window=True,all_minutes_mid_observed=True,mid2=[v-20,v+20,v-40,v],mid2_scale=200000000)
            e.push([r])
        self.assertFalse(e.recovery.data)
        e.push([dict(r,end_ms=t+5*M,start_ms=t,all_minutes_mid_observed=False)])
        self.assertTrue(e.recovery.data);self.assertNotIn(5,e.states)
    def test_service_hook(self):
        class Hook:
            def __init__(self):self.calls=[];self.resets=0
            def reset(self):self.resets+=1
            def push(self,q,rows,candidates,receipt):
                self.calls.append((q,rows,candidates))
                return []
        h=Hook();c=Consumer(admission=h)
        c.push(b'BEGIN F 1\n');c.push(b'BEGIN T 2\n')
        c.push(b'W 1 4 EUR/USD 20261130-12:00:00.000 110000000 110002000 1002\n')
        c.push(b'W 1 5 EUR/USD 20261130-12:01:00.000 110000000 110002000 1003\n')
        self.assertEqual(len(h.calls),2);self.assertEqual(h.calls[-1][1][0]['frame'],'M1')
        c.push(b'END F 1 TRANSPORT_LOST\n');self.assertEqual(h.resets,1)
    def test_receipt_gate(self):
        x,s,q,inp=sample();a=Admission(s,{q.symbol:1000},0.,clock=lambda:3000)
        # Inject a candidate as an explicit fixture, with no warmup; receipt veto
        # must take precedence, and no plan may be emitted from incomplete structure.
        c=x['candidate'];n=(c.event,c.strategy,c.feature,x['technical'],q.at)
        row=dict(frame='M1',end_ms=AT,start_ms=AT-M,full_window=True,all_minutes_mid_observed=True,mid2=[220000000]*4,mid2_scale=200000000)
        out=a.push(q,[row],[n],999);self.assertEqual(out[0]['reason'],'RECEIPT_VETO')
        a.reset();out=a.push(q,[row],[n],3001);self.assertEqual(out[0]['reason'],'RECEIPT_VETO')
        a.reset();out=a.push(q,[row],[n],1000);self.assertEqual(out[0]['reason'],'STRUCTURE_UNAVAILABLE')
        self.assertIsNone(out[0]['plan']);self.assertFalse(out[0]['execution_enabled'])
    def test_live_hook_state(self):
        w=Cache();s=Scheduler(w);a=Admission(s,{'EUR/USD':1000},0.,clock=lambda:1003)
        c=Consumer(admission=a)
        c.push(b'BEGIN F 1\n');c.push(b'BEGIN T 2\n')
        c.push(b'W 1 4 EUR/USD 20261130-12:00:00.000 110000000 110002000 1002\n')
        c.push(b'W 1 5 EUR/USD 20261130-12:01:00.000 110000000 110002000 1003\n')
        self.assertEqual(a.structures['EUR/USD'].states[1][0],c.quotes[-1].at)
        self.assertEqual(c.admission_failures,0)
        c.push(b'END F 1 TRANSPORT_LOST\n');self.assertFalse(a.structures)
    def test_actual_inference_handoff(self):
        path=os.environ.get('R151_MODEL')
        if not path:self.skipTest('pinned model unavailable')
        x,_,q,inp=sample();w=Worker('model',path,15000);self.addCleanup(w.close)
        wait(w,lambda:w.ready or w.held);self.assertTrue(w.ready)
        s=Scheduler(w);s.reset(1)
        for n in (1,5):
            h=x['history'];hist=OrderedDict((AT-(255-i)*n*M,float(v)) for i,v in enumerate(h))
            s.history[('EUR/USD',n)]=hist
            for origin in (AT-2*n*M,AT-n*M):
                ctx=tuple(hist.get(origin-j*n*M,float('nan')) for j in range(255,-1,-1))
                self.assertTrue(w.submit(1,'EUR/USD',n,origin,origin,ctx));wait(w,lambda:w.pending is None)
        self.assertEqual(len(w.completed),4)
        plan,why=decide(s,1,q.symbol,x['candidate'],x['technical'],inp,q,monotonic_ms(),1000,0.)
        self.assertIn(why,('SHADOW_PLAN','MODEL_OR_FIB_VETO','MARKET_VETO','GEOMETRY_VETO','ROUNDING_VETO'))
        if plan:
            self.assertFalse(plan['execution_enabled'])
            binary=os.environ.get('R151_NATIVE')
            if binary:
                import subprocess
                frame=' '.join(str(plan[k]) for k in ('sleeve','signal_ms','quote_ms','stop','target','factor_bp'))+'\n'
                result=subprocess.run([binary,os.environ['R151_DICT']],input=frame,text=True,capture_output=True,timeout=10)
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
                self.assertIn('SHADOW_FIX_DRAFT 1 1000',result.stdout)
                print('ACTUAL_MODEL_TO_NATIVE_FIX_SHADOW_PASS',flush=True)
        print('ACTUAL_MODEL_TO_R146',why,'factor',plan['factor_bp'] if plan else 0,flush=True)
if __name__=='__main__':unittest.main(verbosity=2)
