import unittest
from types import SimpleNamespace as C
from datetime import datetime,timezone
from r98c.bridge import normalize,audit_exits
from r98b.margin import replay

def iso(t):return datetime.fromtimestamp(t/1000,timezone.utc).isoformat(timespec='milliseconds')
def row(**kw):return dict(dict(ci=0,s='LONG_B',t=iso(1000),exit=iso(3000),free=iso(3001),signal_ms=999,entry=2000,initial_stop=1999,final_stop=1999,target=2002,exit_price=2002,level=2000,reason='TARGET',trails=0),**kw)
def q(t,b,a,bu=True,au=True):return dict(at_ms=t,bid=b,ask=a,bid_updated=bu,ask_updated=au)
Q=[q(1000,1999.9,2000),q(2000,1999.5,1999.6),q(3000,2002,2002.1)]
def audit(r=None,ticks=None,contexts=(),deadline=4000):return audit_exits([r or row()],Q if ticks is None else ticks,contexts,{0:deadline})
class Tests(unittest.TestCase):
    def test_paired(self):self.assertEqual(list(normalize([(1,(19999,),(20000,),False)],10,0,True))[0]['ask'],'2000')
    def test_async(self):self.assertEqual(list(normalize([(1,(19999,),(),False),(2,(),(20000,),False)],10,1,False))[0]['bid_updated'],False)
    def test_duplicate(self):
        with self.assertRaises(ValueError):list(normalize([(1,(1,),(2,),False)]*2,1,0,True))
    def test_multi(self):
        with self.assertRaises(ValueError):list(normalize([(1,(1,2),(3,),False)],1,0,True))
    def test_async_tie(self):
        with self.assertRaises(ValueError):list(normalize([(1,(1,),(2,),True)],1,0,False))
    def test_stale(self):
        with self.assertRaises(ValueError):list(normalize([(1,(1,),(),False),(3,(),(2,),False)],1,1,False))
    def test_crossed(self):
        with self.assertRaises(ValueError):list(normalize([(1,(2,),(1,),False)],1,0,True))
    def test_target(self):self.assertEqual(audit(),1)
    def test_early_target(self):
        with self.assertRaises(ValueError):audit(ticks=[Q[0],q(2000,2003,2004),Q[2]])
    def test_early_stop(self):
        with self.assertRaises(ValueError):audit(ticks=[Q[0],q(2000,1998,1999),Q[2]])
    def test_stop_gap(self):self.assertEqual(audit(row(reason='STOP_GAP_OR_SLIPPAGE',exit_price=1998),[Q[0],Q[1],q(3000,1998,1999)]),1)
    def test_wrong_fill(self):
        with self.assertRaises(ValueError):audit(row(exit_price=2001))
    def test_wrong_side(self):
        with self.assertRaises(ValueError):audit(ticks=[q(1000,1999.9,2000,True,False),*Q[1:]])
    def test_no_updated_exit(self):
        with self.assertRaises(ValueError):audit(ticks=[*Q[:2],q(3000,2002,2002.1,False,True)])
    def test_time(self):self.assertEqual(audit(row(reason='TIME',exit_price=2001),[Q[0],Q[1],q(3000,2001,2001.1)],deadline=3000),1)
    def test_trailing(self):self.assertEqual(audit(row(reason='STOP_GAP_OR_SLIPPAGE',exit_price=2000,final_stop=2000.35,trails=1),[Q[0],q(2000,2001,2001.1),q(3000,2000,2000.1)],[C(at=2000,low=2000.5,high=None,atr=1,sd=.5,close=2001)]),1)
    def test_short(self):self.assertEqual(audit(row(s='SHORT_B',initial_stop=2001,final_stop=2001,target=1998,exit_price=1998),[q(1000,2000,2000.1),q(3000,1997.9,1998)]),1)
    def test_missing(self):
        with self.assertRaises(ValueError):audit(ticks=Q[:2])
    def test_three_accounts(self):
        ident=['demo','XAUUSD','gold',0,10000];spec=dict(identity=ident[:3],quote_currency='USD',account_currency='USD',valid_from_ms=0,valid_to_ms=10000,evidence='SYNTHETIC',source='fixture',units_per_lot=100,min_lot='.001',lot_step='.001',max_lot=10,margin_rate='.01',commission_per_lot_side_usd=0,minimum_commission_side_usd=0,other_cost_reserve_usd=0,margin_call_ratio=1,stop_out_ratio='.5',exit_slippage_bps=0,max_tick_gap_ms=2000,margin_mode='ENTRY')
        self.assertEqual(audit(),1)
        out=[replay([row()],{0:f},spec,ident,iter(Q)) for f in (1,1,.5)]
        self.assertEqual([float(r['final_usd']) for r in out],[100.4,100.4,100.2])
if __name__=='__main__':unittest.main()
