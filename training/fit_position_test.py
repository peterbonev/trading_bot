import os
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path
from dataclasses import replace
import numpy as np
import torch
from causal_corpus import decode_capture
from causal_corpus_test import capture,ratio
from frozen_economics_test import models
from fit_position import fit,collect,evaluate,decide,export_dev
from position_replay import Position,Market,Event,Policy,Decision,keep,replay,teacher,PAIR,KEEP
from joint_argmax import Quote


def fixture(t,ident,fold,side,trend,prices):
    opened=t*60000+100;end=opened+600000
    p=Position(ident,1,side,100.,100.-2*side,100.+2*side,opened,end)
    k=Policy(.01,.01,3.,6.,.2,2.,60000,end);events=[];cs={};raws={}
    for i,price in enumerate(prices,1):
        n=t+i;now=n*60000+100;bid,ask=price-.05,price+.05
        raw=bytearray(capture(n,ident*100+i));raw[8:8+17952]=ratio(n,trend)
        off=8+17952;struct.pack_into('<2d',raw,off+26*8,bid,ask)
        c=decode_capture(raw);q=Quote(now,1,bid,ask)
        scale=(bid+(ask-bid)*.5)*c.ratios.values[4,2]
        events.append(Event(Market(q,80.,120.,n,scale,trend)));cs[now]=c;raws[now]=bytes(raw)
    return dict(position=p,events=events,policy=k,captures=cs,raws=raws,fold=fold,info_start_ms=(t-100)*60000,target_end_ms=end)


def paths(t,fold):
    result=[]
    for i,(side,trend,prices) in enumerate(((1,1,[101,101.5,102.5,103,103.5,104,104,104,104,104]),
        (1,-1,[101,100,99,98,97,97,97,97,97,97]),(1,1,[101,102.5,101,100,99,97,97,97,97,97]),
        (-1,-1,[99,98.5,97.5,97,96.5,96,96,96,96,96]),(-1,1,[99,100,101,102,103,103,103,103,103,103]))):
        result.append(fixture(t+240*i,fold*100+i,fold,side,trend,prices))
    return result


def behavior(p,m):
    return Decision(PAIR,p.revision,.5,3.) if p.revision==1 and p.side==m.trend else keep(p,m)


class FitPositionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        torch.set_num_threads(1);torch.manual_seed(29);cls.bank,_=models()
        cls.train=paths(60000,6);cls.test=paths(62400,7)
        cls.f=fit(cls.bank,cls.train,after_ms=48000*60000,sl_axis=(.5,1.),tp_axis=(2.,3.),behavior=behavior,epochs=80)

    def test_resume_and_fit(self):
        r=self.train[0];p=r['position'];events=r['events'];k=r['policy']
        from position_replay import update
        new=update(p,events[0].market,k,behavior(p,events[0].market));self.assertGreater(new.sl,p.entry)
        best,_=teacher(new,events[1:],k,(.5,1.),(2.,3.),resume_ms=events[0].market.quote.ms)
        self.assertIsNotNone(best);self.assertLess(self.f.history[-1],self.f.history[0]);self.assertEqual(self.f.model.native().size,185222)
        self.assertGreater(self.f.counts[PAIR],0);self.assertGreater(sum(self.f.counts),5)
        with self.assertRaises(ValueError):fit(self.bank,self.train,after_ms=self.f.end_ms,sl_axis=(.5,),tp_axis=(3.,),epochs=1)
        with self.assertRaises(ValueError):evaluate(self.f,[{**self.train[0],'fold':7}])
        print('position loss',self.f.history[0],self.f.history[-1],'labels',self.f.counts)

    def test_holdout(self):
        before=self.f.model.native().copy();report=evaluate(self.f,self.test)
        self.assertEqual(report['resolved'],5);self.assertEqual(report['unresolved'],0)
        np.testing.assert_array_equal(before,self.f.model.native());print('position holdout',report)
        with self.assertRaises(ValueError):evaluate(self.f,[self.test[0],self.test[0]])

    def test_native_parity(self):
        exe=os.environ.get('TB_POSITION_EXE')
        if not exe:self.skipTest('set TB_POSITION_EXE')
        with tempfile.TemporaryDirectory() as d:
            bank=Path(d)/'weights';obs=Path(d)/'obs';state=Path(d)/'state';export_dev(bank,self.f)
            for r in self.test:
                p=r['position'];m=r['events'][0].market;k=r['policy'];c=r['captures'][m.quote.ms];obs.write_bytes(r['raws'][m.quote.ms]);a=decide(self.f,c,p,m,k)
                state.write_bytes(struct.pack('<5Qq8d',p.id,p.revision,p.opened,p.deadline,m.quote.ms,p.side,p.entry,p.sl,p.tp,m.lower,m.upper,k.max_sl,k.max_tp,k.max_spread))
                out=np.fromstring(subprocess.check_output([exe,str(bank),str(obs),str(state)],text=True),sep=' ')
                self.assertEqual(int(out[0]),a.action)
                if a.action in (1,2):
                    from position_replay import update
                    new=update(p,m,k,a);np.testing.assert_allclose(out[1:],[new.sl,new.tp],atol=1e-10,rtol=0)

if __name__=='__main__':unittest.main()
