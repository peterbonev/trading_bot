import unittest
from dataclasses import replace
from r171.integration import Bridge, decision, trail, scan, H, EventQuote
from r151.test_admission import sample, AT, Cache
from r150.scheduler import Scheduler
from r169.tiers import Intent, M
from r170.contract import Simulator, Frame, Quote
from r170.test_contract import frame, start, BASE, STEP
from r164.sizing import Rules
from r161.hedge import Policy
from r97d.execution import Context
from r168.test_continuity import cal, quotes

class Idle(Cache):
    def submit(self,*args):pass

def sim():return Simulator('EUR/USD',Rules(1,1),Policy(leverage=30),cost_bps=0)

def fixture():
    x,s,q,inp=sample();q=replace(q,at=AT);c=x['candidate']
    i=Intent(q.symbol,AT,q.at,AT-25*M,1,2,'ADVANCE','FIXTURE')
    cs=[(c.event,c.strategy,c.feature,x['technical'],q.at)]
    rows=[dict(frame='H1',end_ms=AT-(19-j)*H,start_ms=AT-(20-j)*H,
               observed_at_ms=AT-(19-j)*H,full_window=True,all_minutes_mid_observed=True,
               mid2=[220000000+(j%2)*2000000]*4,epoch=1,symbol=q.symbol,
               quality='FULL_OPEN',mid2_scale=200000000) for j in range(20)]
    return x,s,q,inp,i,cs,rows

class Tests(unittest.TestCase):
    def test_actual_plan_and_allocation(self):
        x,s,q,inp,i,cs,rows=fixture()
        d,bb=decision(s,q,100,lambda:102,i,cs,inp,rows,0)
        self.assertEqual(d['reason'],'SHADOW_PLAN');self.assertEqual(bb,(109500000,111500000))
        a=sim()
        early=Intent(q.symbol,AT-5*M,AT-5*M,i.grid_end,1,1,'EARLY_VIRTUAL','FIXTURE')
        a.push(Frame(1,1,q.symbol,Quote(AT-5*M,q.bid,q.ask),90,early))
        q=replace(q,sequence=2);d,bb=decision(s,q,100,lambda:102,i,cs,inp,rows,0)
        self.assertTrue(a.push(Frame(1,2,q.symbol,Quote(q.at,q.bid,q.ask),100,i,d,inp['recovery'],None,bb))['pending'])
        z=a.push(Frame(1,3,q.symbol,Quote(q.at+1,q.bid,q.ask),103))
        self.assertGreater(z['net'],0);self.assertLessEqual(z['net'],819)
        self.assertFalse(a.result()['execution_enabled'])

    def test_unmatched_and_ambiguous(self):
        x,s,q,inp,i,cs,rows=fixture()
        for candidates in ([],cs+cs):
            self.assertEqual(decision(s,q,100,lambda:102,i,candidates,inp,rows,0)[0]['reason'],'NOMINATION_VETO')
        self.assertEqual(decision(s,q,100,lambda:102,replace(i,direction=-1),cs,inp,rows,0)[0]['reason'],'NOMINATION_VETO')

    def test_late_forecast_and_completion(self):
        x,s,q,inp,i,cs,rows=fixture()
        self.assertEqual(decision(s,q,100,lambda:100,i,cs,inp,rows,0)[0]['reason'],'FORECAST_UNAVAILABLE')
        clocks=iter([102,2101])
        self.assertEqual(decision(s,q,100,lambda:next(clocks),i,cs,inp,rows,0)[0]['reason'],'RECEIPT_VETO')

    def test_bands_fail_closed(self):
        x,s,q,inp,i,cs,rows=fixture()
        for bad in (rows[:-1], [dict(r,observed_at_ms=r['end_ms']+1) for r in rows], [dict(r,symbol='GBP/USD') for r in rows]):
            self.assertEqual(decision(s,q,100,lambda:102,i,cs,inp,bad,0)[0]['reason'],'BAND_EVIDENCE_VETO')

    def test_recovery_and_technical(self):
        x,s,q,inp,i,cs,rows=fixture()
        self.assertEqual(decision(s,q,100,lambda:102,i,cs,dict(inp,recovery=replace(inp['recovery'],shock=True)),rows,0)[0]['reason'],'RECOVERY_VETO')
        e,sl,f,t,seen=cs[0]
        self.assertEqual(decision(s,q,100,lambda:102,i,[(e,sl,f,replace(t,h4=-1),seen)],inp,rows,0)[0]['reason'],'TECHNICAL_VETO')

    def test_original_trail(self):
        a=sim();start(a);opened=BASE+2*STEP+2;old=a.pos.stop
        q=EventQuote(1,4,a.symbol,opened+M,110000000,110002000)
        ctx=Context(q.at,(),1.0998,1.1002,.0002,.0001,1.1)
        self.assertTrue(trail(a,q,ctx,opened,100))
        self.assertGreater(a.pos.stop,old)
        self.assertFalse(trail(a,q,replace(ctx,low=1.098),opened,101))

    def test_protect_without_candle_or_forecast(self):
        a=sim();start(a);b=Bridge(a,Scheduler(Idle()))
        b.opened=BASE+2*STEP+2
        q=EventQuote(1,4,a.symbol,BASE+3*STEP,109800000,109802000)
        z=b.push(q,q.at,lambda: q.at)
        self.assertEqual(z['net'],0);self.assertEqual(a.result()['counts']['STOP'],1)
        self.assertEqual(b.count['R147_STOP_BREACHED'],1)

    def test_protection_precedes_analytics_failure(self):
        a=sim();start(a)
        class Broken(Idle):
            def reset(self,e):raise RuntimeError('fixture failure')
        b=Bridge(a,Scheduler(Broken()));b.opened=BASE+2*STEP+2
        q=EventQuote(1,4,a.symbol,BASE+3*STEP,109800000,109802000)
        row=dict(frame='M1',end_ms=q.at,start_ms=q.at-M,observed_at_ms=q.at,quality='FULL_OPEN')
        z=b.push(q,q.at,lambda:q.at,[row])
        self.assertEqual(z['net'],0);self.assertEqual(a.result()['counts']['STOP'],1)
        self.assertEqual(b.count['ANALYTICS_VETO'],1)
        self.assertGreater(b.count['SCHEDULER_RESET_FAILURE'],0)

    def test_exact_expiry_no_later_fill(self):
        x,s,q,inp,i,cs,rows=fixture()
        q=replace(q,at=AT+M,sequence=2);i=replace(i,observed=q.at)
        cs=[(*cs[0][:4],q.at)]
        d,bb=decision(s,q,100,lambda:102,i,cs,inp,rows,0)
        self.assertEqual(d['reason'],'SHADOW_PLAN')
        a=sim();early=Intent(q.symbol,AT-5*M,AT-5*M,i.grid_end,1,1,'EARLY_VIRTUAL','FIXTURE')
        a.push(Frame(1,1,q.symbol,Quote(AT-5*M,q.bid,q.ask),90,early))
        a.push(Frame(1,2,q.symbol,Quote(q.at,q.bid,q.ask),100,i,d,inp['recovery'],None,bb))
        self.assertEqual(a.push(Frame(1,3,q.symbol,Quote(q.at+1,q.bid,q.ask),103))['net'],0)
        self.assertEqual(a.result()['counts']['REQUOTE_VETO'],1)

    def test_unknown_cancels_pending(self):
        a=sim();a.push(frame(1,BASE+STEP,tier=1));a.push(frame(2,BASE+2*STEP,tier=2))
        b=Bridge(a,Scheduler(Idle()));t=BASE+2*STEP+2
        q=EventQuote(1,3,a.symbol,t,110000000,110002000)
        z=b.push(q,t,lambda:t,market_open=False)
        self.assertEqual(z['net'],0);self.assertFalse(z['pending'])
        self.assertEqual(a.result()['counts']['PENDING_INVALIDATED'],1)

    def test_raw_scan_every_quote_and_warmup(self):
        p=[(0,121*M,'OPEN')];c=cal(p);rr=[(t,b,a,100+i) for i,(t,b,a) in enumerate(quotes(p))]
        b=Bridge(sim(),Scheduler(Idle()))
        out=scan(rr,'EURUSD',0,60*M,c.end,c,b,lambda:1000)
        self.assertEqual(out['integration']['counts']['quotes'],len(rr))
        self.assertNotIn('ANALYTICS_VETO',b.count)
        self.assertFalse(out['execution_enabled'])
        self.assertEqual(b.sim.net,0)
        self.assertGreater(b.count['NOMINATION_VETO'],0)
        self.assertEqual(b.sim.result()['turnover'],0)

    def test_binding_before_mutation(self):
        b=Bridge(sim(),Scheduler(Idle()));q=EventQuote(1,1,'EUR/USD',M,110000000,110002000)
        with self.assertRaisesRegex(ValueError,'BATCH_BINDING'):
            b.push(q,1,lambda:1,[dict(observed_at_ms=M+1,end_ms=M,quality='FULL_OPEN')])
        self.assertEqual(b.last_seq,0)

if __name__=='__main__':unittest.main(verbosity=2)
