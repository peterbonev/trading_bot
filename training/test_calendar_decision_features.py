import unittest
from dataclasses import replace
import struct
import numpy as np
from calendar_decision_features import Bank, Market, Position, build, load_bank, digest, canonical, HEADER, WEIGHTS, WIDTHS, predict
from calendar_corpus import WIRE_BYTES, BASE_BYTES, FRAMES

T=50400; DEP=36000; NOW=T*60000+100


def packet(dep=DEP):
    b=bytearray(WIRE_BYTES);struct.pack_into('<8s5Q',b,0,b'TBRATIO2',T,2,6,55,1902)
    for i,step in enumerate(FRAMES):
        o=48+448*i;mask=1|(4|(1<<16)|(1<<20) if i==4 else 0)
        struct.pack_into('<Qd',b,o,mask,(T%step)/step)
        if i==4:struct.pack_into('<d',b,o+8+2*8,.002)
    struct.pack_into('<7Qd12Q',b,BASE_BYTES,7,dep,T-dep,0,0,0,0,0.,*[(T//s*s-dep)//s for s in FRAMES],*FRAMES)
    return bytes(b)


def artifact():
    v=np.zeros(4500+8*WEIGHTS,dtype='<f8');v[2250:4500]=1
    w=v[4500:].reshape(8,WEIGHTS)
    # Carry the calendar run length through one neuron in every layer of momentum.
    off=0
    for i,(a,b) in enumerate(zip(WIDTHS,WIDTHS[1:])):
        w[1,off+(2562 if i==0 else 0)]=.0001 if i==0 else 1.;off+=(a+1)*b
    raw=HEADER.pack(b'TBDEVME2',3,10000,20000,2250,2580,WEIGHTS,*([1]*6))+v.tobytes()
    s=dict(generation=3,train_end=10000,calibration_end=20000,venue='synthetic')
    scope=digest(canonical(s))
    m=canonical(dict(schema='TBCALENDAREXPERTBANK01',status='EXPERT_CALIBRATION_SELECTED',scope=s,
                     scope_sha256=scope,expert_bank_sha256=digest(raw),production_qualified=False))
    return raw,m,scope


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw,cls.m,cls.scope=artifact();cls.bank=load_bank(cls.raw,cls.m,scope=cls.scope,manifest_sha256=digest(cls.m))
        cls.market=Market('XAUUSD',NOW,NOW-50,2499.9,2500.1,.01,.2,1.,1.,500,.1)
        cls.pos=Position(11,1,35000,1,NOW-600000,NOW+1800000,NOW-50,2498.,2490.,2510.,2480.,2520.,T,500,True,False)
    def entry(self,**kw):
        return build(self.bank,kw.pop('wire',packet()),kw.pop('market',self.market),scope=kw.pop('scope',self.scope),session_end_ms=NOW+3600000,**kw)
    def position(self,p=None):
        return build(self.bank,packet(),self.market,scope=self.scope,position=p or self.pos)
    def test_entry_layout(self):
        a=self.entry();x=a.array();self.assertEqual(x.shape,(2840,));self.assertFalse(x.flags.writeable)
        self.assertAlmostEqual(x[2580+16],1.44);self.assertAlmostEqual(x[2580],1/3)
        np.testing.assert_allclose(x[-4:],[.04,.0002,.04,1.],atol=1e-12)
        self.assertEqual(a.identity,self.entry().identity)
    def test_masks(self):
        x=self.entry().array();v=x[2580:2708].reshape(8,16);m=x[2708:2836].reshape(8,16)
        np.testing.assert_array_equal(m[3],np.tile([1,0,1,1],4));self.assertTrue((v[3,1::4]==0).all())
        self.assertTrue((m[np.arange(8)!=3]==1).all())
        self.assertAlmostEqual(v[7,0],np.log(2));self.assertAlmostEqual(v[7,2],0.)
    def test_position_layout(self):
        x=self.position().array();self.assertEqual(x.shape,(2848,))
        np.testing.assert_allclose(x[-12:],[1,.38,1.98,2.02,.04,.5,1/6,.0002,.04,3.98,4.02,.002],atol=1e-12)
        self.assertEqual(self.position(replace(self.pos,side=-1,sl=2510.,tp=2490.)).array()[-12],-1.)
    def test_corrupt_bank(self):
        with self.assertRaises(ValueError):load_bank(self.raw[:-1],self.m,scope=self.scope,manifest_sha256=digest(self.m))
        with self.assertRaises(ValueError):load_bank(self.raw,self.m,scope=self.scope,manifest_sha256='0'*64)
    def test_scope_and_cutoff(self):
        with self.assertRaises(ValueError):self.entry(scope='other')
        with self.assertRaises(ValueError):self.entry(wire=packet(20000))
    def test_stale_future_quote(self):
        for q in (replace(self.market,quote_ms=NOW+1),replace(self.market,quote_ms=NOW-501)):
            with self.assertRaises(ValueError):self.entry(market=q)
    def test_mandatory_close(self):
        for p in (replace(self.pos,halted=True),replace(self.pos,protected_ack=False),replace(self.pos,sl=2500.),replace(self.pos,deadline_ms=NOW),replace(self.pos,lower=2500.)):
            with self.assertRaises(ValueError):self.position(p)
    def test_scale_invariance(self):
        q=self.market;scaled=replace(q,bid=q.bid*1000,ask=q.ask*1000,tick=q.tick*1000,min_distance=q.min_distance*1000)
        np.testing.assert_allclose(self.entry().array(),self.entry(market=scaled).array(),atol=1e-12)
        self.assertNotEqual(self.entry().identity,self.entry(market=scaled).identity)
    def test_exact_identity(self):
        self.assertNotEqual(self.entry().identity,self.entry(market=replace(self.market,symbol='EURUSD')).identity)
        self.assertNotEqual(self.position().identity,self.position(replace(self.pos,revision=2)).identity)
        self.assertEqual(self.position().dependency_start,35000)
        with self.assertRaises(ValueError):self.position(replace(self.pos,dependency_start=20000))

if __name__=='__main__':unittest.main(verbosity=2)
