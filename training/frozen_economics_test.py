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
from fit_method_bank import Net,Bank,Consultant,EXPERT,CONSULTANT,export_dev
from frozen_economics import freeze,predict,geometry,replay,fit,calibrate,evaluate
from joint_argmax import Quote,BUY,SELL,HOLD,STOP,TARGET,TIME


def fixture(t,ident,fold,direction,move):
    raw=bytearray(capture(t,ident));raw[8:8+17952]=ratio(t,direction);c=decode_capture(raw)
    quotes=[Quote(c.now+i*60000,1,99.95+move*i,100.05+move*i) for i in range(61)]
    return dict(capture=c,fold=fold,info_start_ms=(t-100)*60000,target_end_ms=c.now+3600000,quotes=quotes),bytes(raw)


def models():
    # Controlled, deliberately separable fixture. Not a trained market model.
    b=Bank(np.zeros(2232),np.ones(2232),[Net(EXPERT) for _ in range(8)],47000,1,(1,)*6,[],frozenset({1}))
    s=Consultant(Net(CONSULTANT),48000,[],frozenset({2}))
    with torch.no_grad():
        for p in s.model.parameters():p.zero_()
        for l in s.model.layers[:-1]:l.weight[0,0]=1
        s.model.layers[0].weight[0,0]=0;s.model.layers[0].weight[0,11]=1;s.model.layers[0].bias[0]=1
        s.model.layers[-1].bias[:]=torch.tensor([0.,2.,-2.,0.,2.,0.,0.,np.log(np.expm1(.75)),np.log(np.expm1(2.5)),0.,0.],dtype=torch.float64)
    return b,s


class EconomicsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        torch.set_num_threads(1);torch.manual_seed(21);cls.bank,cls.model=models();cls.frozen=freeze(cls.bank,cls.model)
        cls.rows=[[fixture(50400+2400*j+240*i,10+10*j+i,3+j,d,.3*d)[0] for i,d in enumerate((1,-1,1,-1))] for j in range(3)]

    def test_exact_frozen_replay(self):
        r=self.rows[0][0];c=r['capture'];p,_=predict(self.frozen,c);self.assertEqual((p.action,p.horizon),(BUY,15));g,_,why,_=replay(c,p,r['quotes'],60000);self.assertGreater(g,0);self.assertEqual(why,TARGET)
        r=self.rows[0][1];c=r['capture'];q,_=predict(self.frozen,c);self.assertEqual(p.sl,q.sl);self.assertEqual(p.tp,q.tp);g,_,why,_=replay(c,q,r['quotes'],60000);self.assertLess(g,0);self.assertEqual(why,STOP)
        with self.assertRaises(ValueError):replay(c,q,r['quotes'][:4],60000)
        with self.assertRaises(ValueError):replay(c,q,r['quotes'][:2]+r['quotes'][3:],60000)
        quotes=[replace(x,bid=99.95,ask=100.05) for x in r['quotes']];g,_,why,_=replay(c,q,quotes,60000);self.assertLess(g,0);self.assertEqual(why,TIME)
        z=np.array([0.,0.,0.,0.,2.,0.,0.,0.,0.,0.,0.]);self.assertEqual(geometry(c,z).action,HOLD);z[2]=3;z[7:9]=np.log(np.expm1([.75,2.5]));s=geometry(c,z);self.assertEqual(s.action,SELL);self.assertGreater(replay(c,s,r['quotes'],60000)[0],0);z[7]=-100;self.assertIsNone(geometry(c,z))

    def test_fit_calibrate_holdout(self):
        before=self.frozen.consultant.model.native().copy();e=fit(self.frozen,self.rows[0],max_gap_ms=60000,epochs=80)
        self.assertLess(e.history[-1],e.history[0]);self.assertEqual(e.fit_counts['positive'],2);self.assertEqual(e.fit_counts['nonpositive'],2)
        cal=calibrate(e,self.rows[1]);report=evaluate(cal,self.rows[2]);np.testing.assert_array_equal(before,self.frozen.consultant.model.native());self.assertEqual(report['directional'],4);self.assertEqual(report['nonpositive'],2);self.assertLess(report['brier'],.1);self.assertGreater(report['selected'],0);self.assertEqual(report['selected_nonpositive'],0)
        with self.assertRaises(ValueError):evaluate(e,self.rows[2])
        with self.assertRaises(ValueError):calibrate(e,[{**r,'fold':4} for r in self.rows[0]])
        with self.assertRaises(ValueError):evaluate(cal,[{**r,'fold':5} for r in self.rows[1]])
        with self.assertRaises(ValueError):fit(self.frozen,[{**self.rows[0][0],'target_end_ms':self.rows[0][0]['capture'].now}],max_gap_ms=60000,epochs=1)
        with self.assertRaises(ValueError):fit(self.frozen,[self.rows[0][0],self.rows[0][0]],max_gap_ms=60000,epochs=1)
        print('economic loss',e.history[0],e.history[-1]);print('synthetic holdout',report)

    def test_native_geometry(self):
        exe=os.environ.get('TB_GEOMETRY_EXE')
        if not exe:self.skipTest('set TB_GEOMETRY_EXE')
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'dev.bin';obs=Path(d)/'obs.bin'
            for i,side in enumerate((BUY,SELL,HOLD)):
                b,s=models()
                if side!=BUY:
                    with torch.no_grad():s.model.layers[-1].bias[1]=0.;s.model.layers[-1].bias[2]=2. if side==SELL else 0.
                if path.exists():path.unlink()
                export_dev(path,b,s)
                r,raw=fixture(60000+i*240,100+i,5,1,.3);obs.write_bytes(raw);p,_=predict(freeze(b,s),r['capture']);self.assertIsNotNone(p)
                data=np.fromstring(subprocess.check_output([exe,str(path),str(obs)],text=True),sep=' ')
                np.testing.assert_allclose(data,[1,p.action,p.horizon,p.entry,p.sl,p.tp,p.deadline,p.valid_until,p.net_rr],rtol=0,atol=1e-10)
                # Force insufficient broker minimum distance on directional fixture.
                if side==BUY:
                    bad=bytearray(raw);struct.pack_into('<d',bad,8+17952+29*8,10.);obs.write_bytes(bad);self.assertIsNone(predict(freeze(b,s),decode_capture(bad))[0]);self.assertEqual(subprocess.check_output([exe,str(path),str(obs)],text=True).split()[0],'0')

    def test_native_fitted_economics(self):
        exe=os.environ.get('TB_GEOMETRY_EXE')
        if not exe:self.skipTest('set TB_GEOMETRY_EXE')
        e=calibrate(fit(self.frozen,self.rows[0],max_gap_ms=60000,epochs=80),self.rows[1])
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'dev.bin';obs=Path(d)/'obs.bin';head=Path(d)/'test-head.bin'
            export_dev(path,e.frozen.bank,e.frozen.consultant)
            head.write_bytes(torch.cat((e.head.weight,e.head.bias[:,None]),1).detach().numpy().astype('<f8').tobytes())
            for i,side in enumerate((1,-1)):
                r,raw=fixture(60000+240*i,200+i,5,side,.3*side);obs.write_bytes(raw);p,h=predict(e.frozen,r['capture'])
                with torch.no_grad():z=e.head(torch.tensor(h,dtype=torch.float64)).numpy()
                data=np.fromstring(subprocess.check_output([exe,str(path),str(obs),str(head)],text=True),sep=' ')
                np.testing.assert_allclose(data[-2:],z,rtol=1e-10,atol=1e-10)
                self.assertEqual(int(data[0]),int(z[0]>=np.log(.6/.4) and z[1]>0))
                if data[0]:np.testing.assert_allclose(data[1:9],[p.action,p.horizon,p.entry,p.sl,p.tp,p.deadline,p.valid_until,p.net_rr],rtol=0,atol=1e-10)
                print('economic C parity max abs',np.max(abs(data[-2:]-z)))

if __name__=='__main__':unittest.main()
