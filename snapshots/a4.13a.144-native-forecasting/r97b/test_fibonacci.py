import unittest
from dataclasses import replace
from fibonacci import *


def b(i,o,h,l,c):return Bar(i*HOUR,o,h,l,c)

def seq(values,d=1):
    s=LevelState();prev=101 if d==1 else 99;out=[]
    for i,(o,h,l,c) in enumerate(values,1):
        if d==-1:o,h,l,c=200-o,200-l,200-h,200-c
        out.append(s.update(b(i,o,h,l,c),prev,100,d,10));prev=c
    return out,s


REJECT=[(101,102,99,101),(101,103,99,102),(102,104,101,103)]
BREAK=[(99,101,98,99),(99,103,98,102),(101,103,99,102),(102,105,101,104)]


class Tests(unittest.TestCase):
    def test_bad_bar(self):
        with self.assertRaises(ValueError):b(1,100,99,98,100)
        with self.assertRaises(ValueError):Bar(1,100,101,99,100)
    def test_pivot_causal(self):
        s=Structure()
        for i,l in enumerate([99,98,90,98]):self.assertIsNone(s.update(b(i,100,102,l,100),1));self.assertFalse(s.pivots)
        s.update(b(4,100,103,98,100),1);self.assertEqual(s.pivots,[Pivot(2*HOUR,-1,90)])
    def test_swing_and_invalidation(self):
        s=Structure();bars=[b(i,100,h,l,100) for i,(h,l) in enumerate([(102,99),(102,98),(102,90),(102,98),(103,98),(120,98),(105,98),(104,98)])]
        for z in bars[:-1]:self.assertIsNone(s.update(z,2))
        x=s.update(bars[-1],2);self.assertEqual((x.direction,x.span,x.level(500)),(1,30,105));self.assertIsNone(s.update(b(8,100,102,89,100),2))
    def test_gap_clears(self):
        s=Structure()
        for i,l in enumerate([99,98,90,98,99]):s.update(b(i,100,102,l,100),1)
        self.assertTrue(s.pivots);s.update(b(6,100,102,99,100),1);self.assertEqual(s.pivots,[])
    def test_nonmonotonic(self):
        s=Structure();s.update(b(1,100,101,99,100),1)
        with self.assertRaises(ValueError):s.update(b(1,100,101,99,100),1)
    def test_reject_long(self):self.assertEqual(seq(REJECT)[0],[None,None,'A'])
    def test_reject_short(self):self.assertEqual(seq(REJECT,-1)[0],[None,None,'A'])
    def test_break_long(self):self.assertEqual(seq(BREAK)[0],[None,None,None,'B'])
    def test_break_short(self):self.assertEqual(seq(BREAK,-1)[0],[None,None,None,'B'])
    def test_no_same_bar_confirmation(self):
        x,s=seq(REJECT[:2]);self.assertEqual(x,[None,None]);self.assertEqual(s.phase,'REJECT_SEQ')
    def test_invalidation(self):
        x,s=seq(REJECT[:2]+[(102,103,95,98)]);self.assertEqual(x,[None]*3);self.assertEqual(s.phase,'IDLE')
    def test_expired_touch(self):
        s=LevelState();s.update(b(1,101,102,99,101),101,100,1,10)
        for i in range(2,6):self.assertIsNone(s.update(b(i,102,104,102,103),103,100,1,10))
        self.assertEqual(s.phase,'IDLE')
    def test_gap_no_confirmation(self):
        _,s=seq(REJECT[:2]);self.assertIsNone(s.update(b(4,102,104,101,103),102,100,1,10))
    def test_new_swing_skip(self):
        e=Engine();bars=[b(i,100,h,l,100) for i,(h,l) in enumerate([(102,99),(102,98),(102,90),(102,98),(103,98),(120,98),(105,98),(104,98)])]
        for z in bars:self.assertEqual(e.update(z,2),[])
        self.assertEqual(len(e.states),10);self.assertTrue(all(s.phase=='IDLE' for s in e.states.values()))
    def test_engine_confirmed_event(self):
        e=Engine()
        for i,(h,l) in enumerate([(102,99),(102,98),(102,90),(102,98),(103,98),(120,98),(105,98),(104,98)]):e.update(b(i,100,h,l,100),2)
        self.assertEqual(e.update(b(8,104,110,103,108),2),[])
        self.assertEqual(e.update(b(9,107,110,104,109),2),[])
        events=e.update(b(10,109,112,108,111),2)
        self.assertEqual([(x.ratio,x.direction,x.variant,x.level) for x in events],[(500,1,'B',105.)])
        self.assertEqual(e.update(b(11,100,112,89,100),2),[]);self.assertEqual(e.states,{})
    def test_all_sleeves(self):
        s=Swing(Pivot(0,-1,90),Pivot(HOUR,1,110));t=10*HOUR
        for d in (-1,1):
            for v in ('A','B'):
                e=Evidence(t,d if v=='B' else -d,d if v=='B' else -d,50,25,d,(d,d,d),(d,d,d))
                x=Event(t,s,500,d,v,100)
                self.assertEqual(admit(x,e),('LONG' if d==1 else 'SHORT')+'_'+v)
    def test_evidence_gates(self):
        t=10*HOUR;s=Swing(Pivot(0,-1,90),Pivot(HOUR,1,110));x=Event(t,s,500,1,'B',100);e=Evidence(t,1,1,50,25,1,(1,1,1),(1,1,1))
        for bad in (replace(e,at=t+HOUR),replace(e,h4=-1),replace(e,rsi=80),replace(e,adx=19),replace(e,di=-1),replace(e,h1_momentum=(-1,-1,-1)),replace(e,m15_momentum=(1,float('nan'),1))):self.assertIsNone(admit(x,bad))
        self.assertIsNone(admit(replace(x,variant='A'),e))

if __name__=='__main__':unittest.main()
