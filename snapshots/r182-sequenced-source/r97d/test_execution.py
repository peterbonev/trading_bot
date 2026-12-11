import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch
from execution import *
from fibonacci import Event, Pivot, Swing, HOUR
from technical import Feature
from tick_store import Store, Stream, Page

T=60*HOUR

def candidate(d=1,v='B'):
    s=Swing(Pivot(0,-1,90),Pivot(HOUR,1,110))
    e=Event(T,s,500,d,v,100)
    f=Feature(T,100,2,50,0,0,30,d,d,105 if d==1 else 95,6,(1,1,1))
    return Candidate(e,('LONG' if d==1 else 'SHORT')+'_'+v,f)

def context(t=T,low=99,high=101,close=105):return Context(t,(low,high),low,high,2,6,close)

def quote(t,b,a,fresh=True,amb=False):return Quote(t,(b,),(a,),fresh,amb,b,a)

def sim(c,qs,cs=None,**kw):return simulate([c],cs if cs is not None else [context()],qs,cost=0,**kw)

class Tests(unittest.TestCase):
    def test_long_target(self):
        r=sim(candidate(),[quote(T+1,100.4,100.5),quote(T+2,116,116.1)])['raw_candidates'][0]
        self.assertEqual((r['entry'],r['exit_price'],r['reason']),(100.5,115.44,'TARGET'));self.assertGreater(r['gross'],0)
    def test_short_target(self):
        r=sim(candidate(-1),[quote(T+1,99.5,99.6),quote(T+2,83.9,84)])['raw_candidates'][0]
        self.assertEqual((r['entry'],r['exit_price'],r['reason']),(99.5,84.56,'TARGET'))
    def test_long_gap(self):
        r=sim(candidate(),[quote(T+1,100.4,100.5),quote(T+3*M,97,97.1)])['raw_candidates'][0]
        self.assertEqual((r['exit_price'],r['reason']),(97,'STOP_GAP_OR_SLIPPAGE'))
    def test_short_gap(self):
        r=sim(candidate(-1),[quote(T+1,99.5,99.6),quote(T+3*M,103,103.1)])['raw_candidates'][0]
        self.assertEqual(r['exit_price'],103.1);self.assertLess(r['gross'],0)
    def test_ambiguous_exit(self):
        q=Quote(T+2,(116,98),(),False,True,98,None)
        r=sim(candidate(),[quote(T+1,100.4,100.5),q])['raw_candidates'][0]
        self.assertEqual(r['exit_price'],98);self.assertTrue(r['reason'].startswith('STOP'))
    def test_exit_correct_side(self):
        q=Quote(T+2,(),(120,),True,False,100.4,120)
        r=sim(candidate(),[quote(T+1,100.4,100.5),q,quote(T+3,110,110.1)])
        self.assertEqual(r['raw_candidates'],[]);self.assertFalse(r['scoreable'])
    def test_strict_next_quote(self):
        r=sim(candidate(),[quote(T,100.4,100.5),quote(T+1,100.5,100.6),quote(T+2,116,117)])['raw_candidates'][0]
        self.assertEqual(r['entry'],100.6);self.assertEqual(r['t'],iso(T+1));self.assertEqual(r['free'],iso(T+3))
    def test_stale_and_ambiguous_entry(self):
        r=sim(candidate(),[quote(T+1,100.4,100.5,False),quote(T+2,100.4,100.5,True,True),quote(T+3,100.5,100.6),quote(T+4,116,117)])['raw_candidates'][0]
        self.assertEqual(r['t'],iso(T+3))
    def test_expired(self):
        r=sim(candidate(),[quote(T+M+1,100.4,100.5)])
        self.assertEqual(r['rejected'][0]['reason'],'ENTRY_EXPIRED')
    def test_no_geometry_cherry_pick(self):
        r=sim(candidate(),[quote(T+1,109,110),quote(T+2,100.4,100.5),quote(T+3,116,117)])
        self.assertEqual(r['raw_candidates'],[]);self.assertEqual(r['rejected'][0]['reason'],'INVALID_ENTRY_GEOMETRY')
    def test_spread_invalidates_stop(self):
        r=sim(candidate(),[quote(T+1,98,100.5)])
        self.assertEqual(r['rejected'][0]['reason'],'INVALID_ENTRY_GEOMETRY')
    def test_band_clamp_rejection(self):
        c=candidate();c=replace(c,feature=replace(c.feature,bb_mean=105,bb_sd=2.6))
        self.assertIsNone(planned(c,quote(T+1,100.4,100.5),context(),0))
    def test_trailing(self):
        cs=[context(),context(T+HOUR,105,110,110),context(T+2*HOUR,103,110,108)]
        r=sim(candidate(),[quote(T+1,100.4,100.5),quote(T+HOUR,106,106.1),quote(T+HOUR+1,104,104.1)],cs)['raw_candidates'][0]
        self.assertEqual((r['final_stop'],r['trails'],r['exit_price']),(104.5,1,104))
    def test_correction_no_trail(self):
        c=candidate(v='A');c=replace(c,feature=replace(c.feature,bb_mean=100,bb_sd=5))
        r=sim(c,[quote(T+1,100.4,100.5),quote(T+HOUR+1,100.6,100.7)],[context(),context(T+HOUR,101,103,102)])['raw_candidates'][0]
        self.assertEqual((r['trails'],r['reason']),(0,'TIME'))
    def test_time_exit(self):
        r=sim(candidate(),[quote(T+1,100.4,100.5),quote(T+2*HOUR+20,101,102)])['raw_candidates'][0]
        self.assertEqual((r['exit_price'],r['reason']),(101,'TIME'))
    def test_censored(self):
        r=sim(candidate(),[quote(T+1,100.4,100.5)])
        self.assertEqual((r['raw_candidates'],len(r['unresolved']),r['scoreable']),([],1,False))
    def test_quote_reconstruction(self):
        x=list(quotes([(1,100,-1),(3,101,-1),(3,102,-1)],[(1,103,-1)],0,5,1,1,False))
        self.assertTrue(x[0].fresh);self.assertFalse(x[1].fresh);self.assertTrue(x[1].ambiguous);self.assertEqual(x[1].bid,(101,102))
    def test_pivot_confirmation(self):
        p=Pivots(HOUR)
        for i,l in enumerate((99,98,90,98)):self.assertEqual(p.push(i*HOUR,100,102,l,100),(None,None))
        self.assertEqual(p.push(4*HOUR,100,102,99,100),(90,None));self.assertEqual(p.push(6*HOUR,100,102,99,100),(None,None))
    def test_actual_gate_hold(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);ident=dict(venue='pepperstone_demo',symbol='XAUUSD',contract='fixture',start_ms=0,end_ms=M)
            for side,v in [('bid',100),('ask',102)]:
                s=Store(d,Stream('pepperstone_demo','XAUUSD',side,'fixture',1,1));s.acquire(0,M,lambda *a:Page(((0,v,-1),),False,'a'*64),M)
            c=p/'c';build(d,'pepperstone_demo','XAUUSD','fixture',0,M,M,1000,c)
            cal=p/'cal';cal.write_text(json.dumps(dict(kind='R96_CALENDAR1',**ident,intervals=[dict(start_ms=0,end_ms=M,state='OPEN',source='synthetic')])))
            args=(d,c,cal,filehash(cal),None,None)
            self.assertEqual(run(*args)['decision'],'HOLD')
            mock=dict(decision='OFFLINE_REPLAY_ELIGIBLE',identity=list(ident.values()),candle_sha256=filehash(c))
            with patch('execution.audit',return_value=mock):self.assertEqual(run(*args)['decision'],'SHADOW_LEDGER_ONLY')
            mock['candle_sha256']='0'*64
            with patch('execution.audit',return_value=mock):
                with self.assertRaisesRegex(ValueError,'regeneration mismatch'):run(*args)

if __name__=='__main__':unittest.main()
