import os,sys,types,unittest
from dataclasses import replace
from types import SimpleNamespace
from r159.replay import Quote,S
from r160.adapter import Frame,run

# Isolated fixture only: protection.py uses these constants and does not use Quote
# at runtime in bands/tighten. Actual observer dependencies are not mocked as evidence.
if os.environ.get('R160_CONSTANT_FIXTURE')=='1':
    previous=sys.modules.get('events');sys.modules['events']=SimpleNamespace(Quote=Quote,MINUTE=60000,SCALE=S)
    try:from r147.protection import bands,tighten,Position
    finally:
        if previous is None:del sys.modules['events']
        else:sys.modules['events']=previous
else:
    from r147.events import Quote as SourceQuote
    from r147.protection import bands,tighten,Position

H=3600000
AT=20*H
BINARY=os.environ['R156_BINARY']
def rows(t=AT):
    return tuple(dict(frame='H1',epoch=1,symbol='EUR/USD',start_ms=t-(20-i)*H,end_ms=t-(19-i)*H,
        observed_at_ms=t-(19-i)*H,full_window=True,all_minutes_mid_observed=True,mid2=[220000000+(-1)**i*2000000]*4) for i in range(20))
def frame(seq,t,b=110000000,receipt=None,decision=False,side='LONG_A',factor=10000,**kw):
    q=Quote(t,'EUR/USD',b,b+2000);receipt=t if receipt is None else receipt
    p=dict(sleeve=side,signal_ms=AT,quote_ms=t,stop=109900000 if side.startswith('LONG') else 110100000,
        target=110200000 if side.startswith('LONG') else 109800000,factor_bp=factor,horizon_minutes=120,execution_enabled=False)
    d=dict(epoch=1,sequence=seq,symbol=q.symbol,quote_ms=t,bid=q.bid,ask=q.ask,receipt_ms=receipt,decision_ms=receipt+1,
        signal_ms=AT,reason='SHADOW_PLAN',plan=p,execution_enabled=False)
    return Frame(1,seq,q,receipt,(d,) if decision else (),rows() if decision else (),None) if not kw else replace(Frame(1,seq,q,receipt,(d,) if decision else (),rows() if decision else (),None),**kw)
class Tests(unittest.TestCase):
    def go(self,frames,**kw):
        r=run(frames,**(dict(binary=BINARY,bands=bands,tighten=tighten,position_type=Position,cost_bps=0)|kw));self.assertFalse(r['execution_enabled']);self.assertFalse(r['data_qualified']);self.assertEqual(r['admission'],'HOLD');return r
    def test_long_next_quote(self):
        r=self.go([frame(1,AT,decision=True),frame(2,AT+100),frame(3,AT+200,110300000)]);self.assertEqual(len(r['trades']),1);self.assertEqual(r['trades'][0]['opened'],AT+100);self.assertEqual(r['realized_pnl'],178000000);self.assertEqual(r['entry_links'][0]['source_quote_ms'],AT)
    def test_short_next_quote(self):
        r=self.go([frame(1,AT,decision=True,side='SHORT_B'),frame(2,AT+100),frame(3,AT+200,109700000)]);self.assertEqual(r['realized_pnl'],180000000)
    def test_later_receipt_required(self):
        r=self.go([frame(1,AT,receipt=100,decision=True),frame(2,AT+100,receipt=101)]);self.assertEqual(r['adapter_vetoes'][0]['reason'],'ENTRY_EXPIRED_OR_NOT_AVAILABLE');self.assertFalse(r['entry_links'])
    def test_expired(self):
        r=self.go([frame(1,AT,decision=True),frame(2,AT+60001)]);self.assertEqual(r['adapter_vetoes'][0]['reason'],'ENTRY_EXPIRED_OR_NOT_AVAILABLE')
    def test_requote(self):
        r=self.go([frame(1,AT,decision=True),frame(2,AT+100,110190000)]);self.assertEqual(r['adapter_vetoes'][0]['reason'],'REQUOTE_GEOMETRY')
    def test_no_later_quote(self):
        r=self.go([frame(1,AT,decision=True)]);self.assertFalse(r['trades']);self.assertEqual(r['adapter_vetoes'][0]['reason'],'NO_LATER_QUOTE')
    def test_binding(self):
        f=frame(1,AT,decision=True);f.decisions[0]['bid']+=1
        with self.assertRaisesRegex(ValueError,'DECISION_BINDING'):self.go([f])
    def test_band_gap(self):
        f=frame(1,AT,decision=True);f.hourly[0]['full_window']=False
        r=self.go([f,frame(2,AT+100)]);self.assertEqual(r['adapter_vetoes'][0]['reason'],'BAND_EVIDENCE')
    def test_epoch(self):
        with self.assertRaisesRegex(ValueError,'TRACE_ORDER_OR_EPOCH'):self.go([frame(1,AT),frame(2,AT+100,epoch=2)])
    def test_multi(self):
        f=frame(1,AT,decision=True);r=self.go([replace(f,decisions=f.decisions*2),frame(2,AT+100)]);self.assertEqual(r['adapter_vetoes'][0]['reason'],'MULTIPLE_NOMINATIONS')
    def test_trailing_long(self):
        t=AT+H;c=SimpleNamespace(at=t,low=1.1005,high=1.101,atr=.001,sd=.0005,close=1.101)
        r=self.go([frame(1,AT,decision=True,side='LONG_B'),frame(2,AT+100),frame(3,t,110100000,hourly=rows(t),context=c),frame(4,t+100,110020000)]);self.assertEqual(r['trail_updates'],1);self.assertEqual(r['trades'][0]['reason'],'STOP')
    def test_trailing_short(self):
        t=AT+H;c=SimpleNamespace(at=t,low=1.099,high=1.0995,atr=.001,sd=.0005,close=1.099)
        r=self.go([frame(1,AT,decision=True,side='SHORT_B'),frame(2,AT+100),frame(3,t,109900000,hourly=rows(t),context=c),frame(4,t+100,109980000)]);self.assertEqual(r['trail_updates'],1);self.assertEqual(r['trades'][0]['reason'],'STOP')
    def test_a_no_trail(self):
        t=AT+H;c=SimpleNamespace(at=t,low=1.1005,high=1.101,atr=.001,sd=.0005,close=1.101)
        r=self.go([frame(1,AT,decision=True),frame(2,AT+100),frame(3,t,110100000,hourly=rows(t),context=c)]);self.assertEqual(r['trail_updates'],0);self.assertTrue(r['unresolved'])
    def test_old_stop_priority(self):
        t=AT+H;c=SimpleNamespace(at=t,low=1.1005,high=1.101,atr=.001,sd=.0005,close=1.101)
        r=self.go([frame(1,AT,decision=True,side='LONG_B'),frame(2,AT+100),frame(3,t,109800000,hourly=rows(t),context=c)]);self.assertEqual(r['trail_updates'],0);self.assertEqual(r['trades'][0]['reason'],'STOP')
    def test_half(self):
        r=self.go([frame(1,AT,decision=True,factor=5000),frame(2,AT+100)]);self.assertEqual(r['vetoes'][0]['reason'],'FIXTURE_RISK_VETO')
if __name__=='__main__':unittest.main(verbosity=2)
