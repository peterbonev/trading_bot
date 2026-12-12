import unittest
from joint_argmax import Quote
from position_replay import Position, Market, Event, Policy
from mbv_economic_replay import *


class MBVEconomicTest(unittest.TestCase):
    def setUp(self):
        self.p=Position(1,1,1,100,90,110,6000000,6180000)
        self.k=Policy(.01,.1,20,20,.1,2,60000,6180000)
        self.c=Costs(2,3,1)
        self.events=tuple(Event(Market(Quote(t,b,b+.01,'s'),80,120,t//60000,1,1))
                          for t,b in ((6060000,99),(6120000,96),(6180000,91)))
    def factories(self):
        def keep(p,m):return Intent(KEEP,p.revision,m.quote.ms)
        def pair(p,m):
            t=m.quote.ms
            return Intent(PAIR,p.revision,t,t+100,97,105) if p.revision==1 else keep(p,m)
        return {CONSULTANT:lambda:keep,MBV:lambda:pair,COMBINED:lambda:pair}
    def test_paired(self):
        r=paired(self.p,self.events,self.k,self.c,self.factories())
        self.assertEqual(r[FIXED].net_bps,r[CONSULTANT].net_bps)
        self.assertEqual(r[MBV].net_bps,r[COMBINED].net_bps)
        self.assertGreater(r[MBV].net_bps,r[FIXED].net_bps)
        self.assertEqual(r[MBV].reason,'stop')
        self.assertEqual(r[MBV].updates,1)
        self.assertFalse(summarize([r])['economic_qualified'])
    def test_unknown(self):
        events=(replace(self.events[0],ack='unknown'),)+self.events[1:]
        r=paired(self.p,events,self.k,self.c,self.factories())
        self.assertIsNone(r[MBV].net_bps)
        self.assertEqual(summarize([r])['unresolved'],1)
    def test_purge(self):
        a,b,c=purged_split([(1,1,20,0),(2,30,70,0),(3,80,100,0)],50,5)
        self.assertEqual([x[0] for x in a+b+c],[1,3,2])


if __name__=='__main__':unittest.main()
