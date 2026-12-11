import math
import struct
import unittest
from dataclasses import replace
import numpy as np
from causal_corpus import (decode_ratios, decode_capture, join_records, fit_normalizer,
                           normalize, expert_input, RATIO_BYTES, OBS_BYTES)
from expert_targets import Bar, LabelPolicy, expert_targets, assemble
from joint_argmax import Quote, Policy, HORIZONS

T=50400


def ratio(t=T, direction=1, missing=False):
    out=bytearray(struct.pack('<8s5Q',b'TBRATIO1',t,1,6,55,1902))
    for step in (1,5,15,30,60,240):
        v=[0.]*55;v[0]=(t%step)/step;v[2]=.01;v[7]=.2*direction;v[8]=.4*direction;v[9]=.01*direction;v[10]=.3;v[11]=v[12]=direction
        v[16]=0;v[17]=-1;v[20]=1
        mask=sum(1<<i for i in (0,1,2,7,8,9,10,11,12,16,17,20))
        if missing:mask &= ~(1<<7|1<<16);v[7]=v[16]=0
        out.extend(struct.pack('<Q55d',mask,*v))
    out.extend(struct.pack('<1902d',*([0.]*1902)))
    assert len(out)==RATIO_BYTES
    return bytes(out)


def capture(t=T, ident=1):
    now=t*60000+100
    w=bytearray(206*8)
    def u(i,x):struct.pack_into('<Q',w,8*i,x)
    def d(i,x):struct.pack_into('<d',w,8*i,x)
    for i,x in enumerate((ident,2,3,4,5,t,1,t-100,t-100)):u(i,x)
    for i,x in enumerate((now,now+3600000,now-50),23):u(i,x)
    for i,x in enumerate((99.95,100.05,.01,.01,1.,1.),26):d(i,x)
    u(32,500);u(33,300)
    for i,x in enumerate((.2,4.,.2,6.,1.,.6,.2),34):d(i,x)
    # Failed inference, all trace and proposal fields zero; valid causal capture.
    raw=b'TBADOBS1'+ratio(t)+w
    assert len(raw)==OBS_BYTES
    return bytes(raw)


def history(delta=.1):
    past=[Bar(t,100.,100.,100.,100.) for t in range(T-60,T+1)]
    future=[]
    for i in range(1,61):
        o=100.+delta*(i-1);c=100.+delta*i
        future.append(Bar(T+i,o,max(o,c),min(o,c),c))
    ep=[decode_ratios(ratio(T+h)) for h in HORIZONS]
    return past,future,ep


class CorpusTests(unittest.TestCase):
    def test_native_wire_and_join(self):
        raw=capture();c=decode_capture(raw);self.assertEqual(c.id,1);self.assertEqual(expert_input(c.ratios).shape,(2562,))
        no=b'TBADOUT1'+struct.pack('<21Q',1,*([0]*20))
        r=b'TBADREF1'+struct.pack('<20Q',1,c.now,1,0,1,*([0]*14),2)
        self.assertEqual(join_records([raw],[r],[no])[0][1:],(r,no))
        self.assertEqual(join_records([raw],[],[])[0][1:],(None,None))
        for args in (([raw,raw],[],[]),([raw],[r,r],[]),([raw],[],[no,no]),([],[],[no])):
            with self.assertRaises(ValueError):join_records(*args)
        for bad in (raw[:-1],raw+b'X',b'BADMAGIC'+raw[8:]):
            with self.assertRaises(ValueError):decode_capture(bad)
        bad=bytearray(raw);struct.pack_into('<Q',bad,8+48,1<<63)
        with self.assertRaises(ValueError):decode_capture(bad)
        bad=bytearray(no);struct.pack_into('<d',bad,8+20*8,1.)
        with self.assertRaises(ValueError):join_records([raw],[],[bad])

    def test_normalization(self):
        r=decode_ratios(ratio());m=decode_ratios(ratio(direction=-1,missing=True))
        mean,scale=fit_normalizer([r,m]);self.assertEqual(mean[7],.2);self.assertEqual(scale[7],1)
        a=normalize(m,mean,scale);self.assertEqual(a[7],0);self.assertEqual(a[2232+7],0)
        self.assertEqual(mean[11],0);self.assertEqual(scale[11],1);self.assertEqual(a[11],-1)

    def test_expert_targets(self):
        r=decode_ratios(ratio());past,future,ep=history();y,m=expert_targets(r,past,future,ep)
        self.assertEqual(y.shape,(8,16));self.assertTrue(m.all());self.assertEqual(y[0,0],1);self.assertEqual(y[2,0],1);self.assertEqual(y[4,0],1);self.assertEqual(y[5,0],1);self.assertEqual(y[6,0],1);self.assertEqual(y[7,1],0)
        self.assertAlmostEqual(y[5,3],.6);self.assertAlmostEqual(y[7,2],1e4*math.log(100.5/100));self.assertTrue(np.all(y[4].reshape(4,4).sum(1)==1))
        # R1 touched on 15-minute interval, S1 never touched.
        self.assertEqual(y[3,5],1);self.assertEqual(y[3,6],0)
        _,future,_=history(-.1);z,_=expert_targets(r,past,future,ep);self.assertEqual(z[0,1],1);self.assertEqual(z[5,1],1)
        _,future,_=history(0);z,mask=expert_targets(r,past,future,ep);self.assertEqual(z[0,2],1);self.assertEqual(z[2,2],1);self.assertEqual(z[5,2],1);self.assertFalse(mask[5,3]);self.assertFalse(mask[4].any())
        z,mask=expert_targets(decode_ratios(ratio(missing=True)),past,future,ep);self.assertFalse(mask[1,0]);self.assertFalse(mask[3,0]);self.assertFalse(mask[3,3])
        with self.assertRaises(ValueError):expert_targets(r,past,future[:-1],ep)
        with self.assertRaises(ValueError):expert_targets(r,past,future,ep[::-1])

    def test_assemble(self):
        c=decode_capture(capture());past,future,ep=history();q=[Quote(c.now+i*60000,1,99.95+.1*i,100.05+.1*i) for i in range(61)]
        k=Policy(.01,.01,1.,1.,.2,4.,.2,6.,1.,.2,60000)
        lo=(T-100)*60000;hi=c.now+3600001
        kw=dict(stops=(.5,1.,2.),targets=(1.,2.,3.),replay_policy=k,info_start_ms=lo,blocks=[(lo,hi)])
        a=assemble(c,past,future,ep,q,**kw);self.assertEqual(a['fold'],0);self.assertEqual(a['joint'].action,1);self.assertEqual(a['arima'].forecast_bps,(0.,)*4);self.assertEqual(a['target_end_ms'],hi-1)
        self.assertIsNone(assemble(c,past,future,ep,q,**{**kw,'blocks':[(lo,hi-1)]}))
        with self.assertRaises(ValueError):assemble(c,past,future,ep,q,**{**kw,'replay_policy':replace(k,fee_bps=2.)})
        with self.assertRaises(ValueError):assemble(c,past,future,ep,q,**{**kw,'info_start_ms':c.now})


if __name__=='__main__':unittest.main()
