"""Synthetic V2 expert target/normalization contracts; no model fitting."""
import struct
import tempfile
import unittest
from pathlib import Path
import numpy as np
from calendar_corpus import BASE_BYTES, FRAMES, WIRE_BYTES, decode
from calendar_corpus_test import fixture
from calendar_experts import NUMERIC, INPUT, BASE_NUMERIC, BASE_INPUT, prepare, _prepare_packet
from calendar_expert_labels import targets, Bar, HORIZONS
from fit_calendar_experts import fit_normalizer, decode_targets, pack_bank, campaign, WEIGHTS
from venue_training import Scope


def at(t):
    dep=24000;b=bytearray(WIRE_BYTES)
    struct.pack_into('<8s5Q',b,0,b'TBRATIO2',t,2,6,55,1902)
    for i,step in enumerate(FRAMES):
        struct.pack_into('<Q3d',b,48+448*i,(1<<55)-1,(t%step)/step,0.,.01)
    counts=[(t//step*step-dep)//step for step in FRAMES]
    struct.pack_into('<7Qd12Q',b,BASE_BYTES,17,dep,t-dep,0,0,0,0,0.,*counts,*FRAMES)
    return bytes(b)


def scope():
    return Scope('dukascopy','jforex','demo',1,1,'a'*64,'b'*64,'c'*64,
                 'd'*64,'e'*64,'f'*64,'0'*64,50000,60000)


class ExpertContracts(unittest.TestCase):
    def test_native_target_shapes(self):
        t=38400
        past=[Bar(j,100.,100.1,99.9,100.) for j in range(t-60,t+1)]
        future=[Bar(j,100.,100.1,99.9,100.) for j in range(t+1,t+61)]
        y,m,a=decode_targets(targets(at(t),past,future,[at(t+h) for h in HORIZONS]))
        self.assertEqual(y.shape,(8,16))
        self.assertTrue(m.any(axis=1).all())
        self.assertTrue(np.all(a==0))
        self.assertTrue(np.all(y[0].reshape(4,4)[:,2]==1))
        self.assertTrue(np.all(y[0].reshape(4,4)[:,3]==0))

    def test_normalizer_and_shared_kernel(self):
        a,b=fixture()[0],fixture(True)[0]
        mean,scale=fit_normalizer([decode(a),decode(b)])
        self.assertEqual(mean.shape,(NUMERIC,))
        self.assertEqual((mean[BASE_NUMERIC+2],scale[BASE_NUMERIC+2]),(0,1))
        self.assertEqual(mean[BASE_NUMERIC+5],12.5)
        for i,raw in enumerate((a,b)):
            p=decode(raw)
            x=prepare(raw,mean,scale,[1]*6,1)
            self.assertEqual(x,_prepare_packet(p,mean,scale,[1]*6))
            self.assertEqual((len(x),x[BASE_INPUT+2]),(INPUT,i))
            if not i:self.assertEqual(x[BASE_INPUT+3:BASE_INPUT+6],(0.,0.,0.))
        with self.assertRaises(ValueError):prepare(a,mean,scale,[1]*6,decode(a).origin)

    def test_invalid_targets(self):
        y=np.zeros((8,16));m=np.zeros((8,16),bool)
        target=dict(expert_y=y.tolist(),expert_mask=m.tolist(),arima_forecast_bps=[0]*4)
        decode_targets(target)
        target['expert_y'][0][0]=1
        with self.assertRaises(ValueError):decode_targets(target)
        target['expert_y'][0][0]=0
        target['expert_mask'][0][0]=1
        with self.assertRaises(ValueError):decode_targets(target)

    def test_native_development_weight_layout(self):
        class Fake:
            def native(self):return np.zeros(WEIGHTS)
        raw=pack_bank(scope(),np.zeros(NUMERIC),np.ones(NUMERIC),[Fake() for _ in range(8)])
        self.assertEqual(raw[:8],b'TBDEVME2')
        self.assertEqual(len(raw),104+8*(2*NUMERIC+8*WEIGHTS))
        self.assertEqual(struct.unpack_from('<8s6Q6Q',raw)[1:7],(1,50000,60000,NUMERIC,INPUT,WEIGHTS))

    def test_preflight_holds_without_admission(self):
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaises(ValueError):
                campaign([scope()],root,{},cycles=1,master_seed=7)
            self.assertFalse(list(Path(root).iterdir()))


if __name__=='__main__':unittest.main()
