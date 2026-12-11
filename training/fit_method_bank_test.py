import os
import struct
import subprocess
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
import numpy as np
import torch
from causal_corpus import decode_capture, decode_ratios
from causal_corpus_test import capture, ratio, history, T
from expert_targets import assemble
from joint_argmax import Quote, Policy, HORIZONS
from fit_method_bank import (fit_bank,fit_consultant,fit_adaptive,adaptive_row,bank_input,export_dev,tensor,expert_loss)


def sample(t,ident,fold,direction):
    raw=bytearray(capture(t,ident));raw[8:8+17952]=ratio(t,direction)
    c=decode_capture(raw);past,future,_=history(.1*direction)
    past=[replace(b,minute=b.minute+t-T) for b in past];future=[replace(b,minute=b.minute+t-T) for b in future]
    ep=[decode_ratios(ratio(t+h,direction)) for h in HORIZONS]
    qs=[Quote(c.now+i*60000,1,99.95+.1*direction*i,100.05+.1*direction*i) for i in range(61)]
    lo=(t-100)*60000;hi=c.now+3600001
    r=assemble(c,past,future,ep,qs,stops=(.5,1.,2.),targets=(1.,2.,3.),replay_policy=Policy(.01,.01,1.,1.,.2,4.,.2,6.,1.,.2,60000),info_start_ms=lo,blocks=[(lo,hi)])
    r['fold']=fold;return r,bytes(raw)


def adaptive_fixture(t,ident,positive,accepted):
    raw=bytearray(capture(t,ident));raw[8:8+17952]=ratio(t,1 if positive else -1);offset=8+17952;now=t*60000+100
    def u(i,x):struct.pack_into('<Q',raw,offset+i*8,x)
    def d(i,x):struct.pack_into('<d',raw,offset+i*8,x)
    u(41,1);u(42,2)
    for i in range(8):u(43+i,65535)
    # Synthetic causal trace variation independent of the economic label.
    d(179,1. if accepted else -1.)
    for i,x in enumerate((t,1,now-50,now+300,now+300000,1,5,1),190):u(i,x)
    for i,x in enumerate((100.05,99.,102.,1.05,1.95,.7,12.,1.5),198):d(i,x)
    c=decode_capture(raw)
    ref=struct.pack('<8s8Q3d5Q3dQ',b'TBADREF1',ident,now,1,0,1,1,5,2 if accepted else 1,100.05,99.,102.,1,1,1,1,1,0.,0.,0.,2)
    exit=101.05 if positive else 99.05;net=1e4*((exit-100.05)-.02)/100.05
    out=struct.pack('<8s10Q6d4Qd',b'TBADOUT1',ident,ident,ident,now+1,now+60000,1,1,2,1,1,100.05,exit,1.,.02,99.,102.,1,int(positive),1,0,net)
    return {'capture':c,'fold':2,'info_start_ms':(t-100)*60000,'target_end_ms':now+60000,'reference':ref,'outcome':out}


class FitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        torch.set_num_threads(1);torch.manual_seed(19)
        cls.early=[sample(48000+240*i,1+i,0,d)[0] for i,d in enumerate((1,-1,1,-1))]
        cls.later=[sample(50400+240*i,10+i,1,d)[0] for i,d in enumerate((1,-1,1,-1))]
        cls.bank=fit_bank(cls.early,generation=3,epochs=15)
        cls.consultant=fit_consultant(cls.bank,cls.later,epochs=20)
    def test_training_and_cutoff(self):
        self.assertTrue(all(h[-1]<h[0] for h in self.bank.history));self.assertLess(self.consultant.history[-1],self.consultant.history[0])
        with self.assertRaises(ValueError):fit_consultant(self.bank,[{**self.early[0],'fold':1}],epochs=1)
        with self.assertRaises(ValueError):fit_bank([self.early[0],self.early[0]],generation=4,epochs=1)
        self.assertEqual(self.bank.models[0].native().size,168240);self.assertEqual(self.consultant.model.native().size,184795)
        print('expert losses',[(round(h[0],6),round(h[-1],6)) for h in self.bank.history]);print('consultant loss',self.consultant.history[0],self.consultant.history[-1])
    def test_masks_and_independent_labels(self):
        z=torch.zeros((1,16),dtype=torch.float64,requires_grad=True);y=z.detach().clone();m=torch.zeros_like(z,dtype=torch.bool);m[0,0]=True
        with self.assertRaises(ValueError):expert_loss(z,y,m,0,torch.ones(16))
        m.zero_();m[0,3]=True;y[0,3]=1.;expert_loss(z,y,m,0,torch.ones(16)).backward();self.assertEqual(torch.count_nonzero(z.grad).item(),1)
        rows=[adaptive_fixture(52800+i*240,30+i,p,a) for i,(p,a) in enumerate(((True,False),(False,True),(True,True),(False,False)))]
        r=rows[0];x,y,m,_=adaptive_row(self.bank,r['capture'],r['reference'],r['outcome']);x2,y2,m2,_=adaptive_row(self.bank,r['capture'],None,None)
        np.testing.assert_array_equal(x,x2);self.assertTrue(m.all());self.assertFalse(m2.any());self.assertGreater(y[2],0);self.assertEqual(y[0],0)
        net,h,count=fit_adaptive(self.bank,self.consultant,rows,epochs=15);self.assertLess(h[-1],h[0]);np.testing.assert_array_equal(count,[4,4,4]);print('adaptive loss',h[0],h[-1])
    def test_export_and_native_parity(self):
        _,raw=sample(54000,100,2,1);c=decode_capture(raw);x,v,m=bank_input(self.bank,c)
        with torch.no_grad():logits=self.consultant.model(tensor(x)[None,:]).numpy().ravel()
        np.testing.assert_array_equal(logits[9:],0.)
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'dev.bin';q=Path(d)/'capture.bin';export_dev(p,self.bank,self.consultant);q.write_bytes(raw)
            self.assertEqual(p.stat().st_size,88+8*(4464+8*168240+184795));self.assertEqual(p.read_bytes()[:8],b'TBDEVME1')
            with self.assertRaises(FileExistsError):export_dev(p,self.bank,self.consultant)
            exe=os.environ.get('TB_PARITY_EXE')
            if not exe:self.skipTest('set TB_PARITY_EXE for actual C11 inference parity')
            data=np.fromstring(subprocess.check_output([exe,str(p),str(q)],text=True),sep=' ');self.assertEqual(data.size,147)
            native=data[:136].reshape(8,17);expected=np.sum(m*np.array([1<<i for i in range(16)]),axis=1);np.testing.assert_array_equal(native[:,0],expected)
            np.testing.assert_allclose(native[:,1:],v,rtol=1e-10,atol=1e-10);np.testing.assert_allclose(data[136:],logits,rtol=1e-10,atol=1e-10)
            print('native parity max abs',np.max(abs(native[:,1:]-v)),np.max(abs(data[136:]-logits)))

if __name__=='__main__':unittest.main()
