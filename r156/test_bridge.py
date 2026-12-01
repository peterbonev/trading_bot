import os
import random
import unittest
from pathlib import Path
from r155.test_handoff import fixture
from r156.bridge import evaluate

S=100000000
BINARY=os.environ['R156_BINARY']

def ceil(a,b):return (a+b-1)//b

def reference(s,d,cap):
    p=d['plan'];a=s['account'];pair=d['symbol'];bid=d['bid'];ask=d['ask'];buy=p['sleeve'].startswith('LONG')
    tick,pip=(100000,1000000) if pair=='USD/JPY' else (1000,10000)
    slip=pip//2;entry=ask+slip if buy else bid-slip;exit=p['stop']-slip if buy else p['stop']+slip
    if min(entry,exit)<=0 or (ask-bid)*10>20*pip or p['stop']%tick or p['target']%tick:return (0,0,0,0,0)
    def amounts(q):
        loss=ceil(q*abs(entry-exit),S)
        if pair=='USD/JPY':loss=ceil(loss*S,min(bid,exit))
        loss+=S//10
        gross=q if pair=='USD/JPY' else ceil(q*max(ask,entry),S)
        margin=ceil(gross,min(100,a['leverage']))
        return loss,gross,margin
    def select(limit,budget):
        best=0
        for q in range(1000*S,min(5000*S,limit)+1,1000*S):
            loss,gross,margin=amounts(q)
            if loss<=budget and loss<=4*S and loss<a['equity'] and gross<=5000*S and margin+20*S+loss<=a['margin']:best=q
        return best
    base=select(cap,2*S);factor=p['factor_bp'];qty=select(base*factor//10000,2*S*factor//10000)
    return (base,qty,*amounts(qty)) if qty else (base,0,0,0,0)


def sample(pair='EUR/USD',buy=True,factor=10000,spread=2,dist=100):
    s,d=fixture();old=d['symbol'];tick=100000 if pair=='USD/JPY' else 1000
    bid={'EUR/USD':110000000,'GBP/USD':125000000,'USD/JPY':15000000000}[pair];ask=bid+spread*tick
    for k in ('books','exposures','instrument_status'):s[k][pair]=s[k].pop(old)
    s['books'][pair].update(bid=bid,ask=ask);d.update(symbol=pair,bid=bid,ask=ask)
    d['plan'].update(sleeve='LONG_A' if buy else 'SHORT_B',stop=bid-dist*tick if buy else ask+dist*tick,
                     target=ask+200*tick if buy else bid-200*tick,factor_bp=factor)
    return s,d

class Tests(unittest.TestCase):
    def run_case(self,s,d,cap=5000*S,**kw):
        r=evaluate(s,d,**(dict(binary=BINARY,now=1100,cap=cap,unresolved=0)|kw))
        self.assertEqual(r['admission'],'HOLD');self.assertFalse(r['execution_enabled']);self.assertFalse(r['inventory_complete']);return r
    def test_known(self):
        r=self.run_case(*fixture());self.assertEqual((r['quantity'],r['planned_loss'],r['additional_margin']),(1000*S,122000000,1100070000))
    def test_half_never_rounds_up(self):
        r=self.run_case(*sample(factor=5000));self.assertEqual(r['base_quantity'],1000*S);self.assertEqual(r['quantity'],0)
        r=self.run_case(*sample(factor=5000,dist=5));self.assertTrue(r['math_pass']);self.assertLessEqual(r['quantity'],r['base_quantity']//2)
    def test_parity(self):
        rng=random.Random(156)
        for i in range(120):
            s,d=sample(rng.choice(('EUR/USD','GBP/USD','USD/JPY')),rng.choice((True,False)),rng.choice((5000,10000)),rng.randint(1,25),rng.randint(1,200))
            s['account'].update(equity=rng.randint(10,200)*S,margin=rng.randint(0,100)*S,leverage=rng.choice((10,20,50,100)))
            cap=rng.randint(500,5500)*S
            with self.subTest(i=i):
                r=self.run_case(s,d,cap);self.assertEqual(tuple(r[k] for k in ('base_quantity','quantity','planned_loss','gross_usd','additional_margin')),reference(s,d,cap))
    def test_handoff_veto(self):
        s,d=fixture();s['exposures']['EUR/USD']['amount']=1
        self.assertEqual(self.run_case(s,d)['reason'],'NONZERO_EXPOSURE_UNQUALIFIED')
        self.assertEqual(self.run_case(*fixture(),unresolved=1)['reason'],'UNRESOLVED_COMMANDS')
        self.assertFalse(self.run_case(*fixture(),now=3001)['math_pass'])
    def test_invalid_binary(self):
        self.assertEqual(self.run_case(*fixture(),binary='/no/such/binary')['reason'],'NATIVE_DIAGNOSTIC_HOLD')
        self.assertEqual(self.run_case(*fixture(),binary='/bin/true')['reason'],'NATIVE_DIAGNOSTIC_HOLD')
    def test_native_malformed(self):
        import subprocess
        for frame in ('garbage\n','R156_FIXTURE_ONLY EUR/USD LONG_A 1 2 4 3 4 110000000 110002000 1000 1100 10000000000 8000000000 100 999 109900000 110200000 10000 100000000000 0 2000 5000 60000 60000 trailing\n'):
            r=subprocess.run([BINARY],input=frame,text=True,capture_output=True,timeout=5);self.assertEqual(r.returncode,2);self.assertEqual(r.stdout,'R156_INPUT_HOLD\n')

if __name__=='__main__':unittest.main(verbosity=2)
