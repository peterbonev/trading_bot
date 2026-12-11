import copy
import tempfile
import unittest
from pathlib import Path
from comparison import *

H=3600000

def iso(t):return dt.datetime.fromtimestamp(t/1000,UTC).isoformat(timespec='milliseconds')

def row(i,h,g,s='LONG_B',regime=1,duration=1000,offset=1,level=99):
    signal=h*H;t=signal+offset;x=t+duration;d=1 if s.startswith('LONG') else -1
    return dict(ci=i,signal_ms=signal,t=iso(t),exit=iso(x),free=iso(x+1),s=s,regime=regime,entry=100.,level=level,exit_price=100*(1+d*g/10000),gross=g,net_bps=g-5,planned_risk_bps=20)

def warning(h,state='STABLE',d=1):return dict(at=iso(h*H),direction=d,state=state,reason='SYNTHETIC',h1_available=state not in ('UNKNOWN','SIDEWAYS'))

def fixture(rows=None,warnings=None):
    a=dict(identity=['pepperstone_demo','XAUUSD','fixture',0,48*H],candle_sha256='a'*64,calendar_sha256='b'*64,review_sha256='c'*64,decision='OFFLINE_REPLAY_ELIGIBLE')
    sh=dict(kind='R97D_SHADOW1',audit=a,decision='SHADOW_LEDGER_ONLY',live_trading_authorized=False,scoreable=True,unresolved=[],additional_cost_bps=5,raw_candidates=rows if rows is not None else [row(0,1,20),row(1,2,-30),row(2,3,20),row(3,4,20),row(4,5,20)])
    o=dict(kind='R97_ORACLE_REPLAY1',audit=copy.deepcopy(a),decision='ORACLE_DIAGNOSTIC_ONLY',live_trading_authorized=False,model_sha256=MODEL_SHA256,warnings=warnings if warnings is not None else [warning(1),warning(2,'REVERSAL_WARNING'),warning(3,'UNKNOWN'),warning(4,'WEAKENING'),warning(5)])
    return sh,o

class Tests(unittest.TestCase):
    def test_attribution(self):
        r=compare(*fixture());a=r['arms'];self.assertEqual([a[k]['metrics']['weighted_net_bps'] for k in ARMS],[25,10,37.5]);self.assertEqual(r['availability_effect']['delta_bps'],-15);self.assertEqual(r['warning_effect']['delta_bps'],27.5);self.assertEqual(r['total_effect']['delta_bps'],12.5)
    def test_hold(self):
        s,o=fixture();s['audit']['decision']='HOLD';self.assertEqual(compare(s,o)['decision'],'HOLD')
    def test_unsettled(self):
        s,o=fixture();s['unresolved']=[{}];self.assertEqual(compare(s,o)['decision'],'HOLD')
    def test_binding(self):
        for k in ('identity','candle_sha256','calendar_sha256','review_sha256'):
            s,o=fixture();o['audit'][k]='other'
            with self.assertRaises(ValueError):compare(s,o)
    def test_model(self):
        s,o=fixture();o['model_sha256']='bad'
        with self.assertRaises(ValueError):compare(s,o)
    def test_duplicate(self):
        s,o=fixture();s['raw_candidates'].append(s['raw_candidates'][0])
        with self.assertRaises(ValueError):compare(s,o)
    def test_invalid_return(self):
        s,o=fixture();s['raw_candidates'][0]['net_bps']=999
        with self.assertRaises(ValueError):compare(s,o)
    def test_invalid_lifecycle(self):
        s,o=fixture();s['raw_candidates'][0]['free']=s['raw_candidates'][0]['exit']
        with self.assertRaises(ValueError):compare(s,o)
    def test_warning_after_signal(self):
        r=compare(*fixture([row(0,1,20,offset=H+1)],[warning(2)]));self.assertEqual(r['arms']['oracle']['metrics']['n'],0)
    def test_stale(self):
        r=compare(*fixture([row(0,6,20)],[warning(1)]));self.assertEqual(r['arms']['oracle']['decisions'][0]['reason'],'STALE_OR_MISSING')
    def test_correction(self):
        r=compare(*fixture([row(0,1,20,'SHORT_A')],[warning(1,'REVERSAL_WARNING')]));self.assertEqual(r['arms']['oracle']['metrics']['weight_units'],1)
    def test_busy_and_displacement(self):
        r=compare(*fixture([row(0,1,-30,duration=2*H),row(1,2,20,'SHORT_A')],[warning(1,'REVERSAL_WARNING'),warning(2)]));self.assertEqual(r['arms']['technical']['decisions'][1]['status'],'BUSY');self.assertEqual(r['total_effect']['added'],1);self.assertEqual(r['total_effect']['delta_bps'],50)
    def test_tie_no_outcome_selection(self):
        rows=[row(0,1,100,level=98),row(1,1,-20,level=99.9)];r=compare(*fixture(rows,[warning(1)]));self.assertEqual(r['arms']['technical']['decisions'][0]['ci'],1)
        rows[0]=row(0,1,-90,level=98);self.assertEqual(compare(*fixture(rows,[warning(1)]))['arms']['technical']['decisions'][0]['ci'],1)
    def test_unknown_state(self):
        s,o=fixture();o['warnings'][0]['state']='UNRECOGNIZED'
        with self.assertRaises(ValueError):compare(s,o)
    def test_future_warning_mutation(self):
        s,o=fixture();r=compare(s,o);o['warnings'][-1]['state']='REVERSAL_WARNING';z=compare(s,o);self.assertEqual(r['arms']['oracle']['decisions'][:-1],z['arms']['oracle']['decisions'][:-1])
    def test_empty(self):self.assertEqual(compare(*fixture([],[]))['decision'],'NO_CANDIDATES')
    def test_pin(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'a';p.write_text('{}');self.assertEqual(pin(p,hashlib.sha256(p.read_bytes()).hexdigest()),{})
            with self.assertRaises(ValueError):pin(p,'0'*64)

if __name__=='__main__':unittest.main()
