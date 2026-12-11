import unittest
from dataclasses import replace
from joint_argmax import Quote
from position_replay import Position,Market,Event,Policy,Decision,replay,keep,teacher,KEEP,EXTEND,PAIR,CLOSE

T=60000000
K=Policy(.01,.05,3,6,.2,2,60000,T+600000)
P=Position(1,1,1,100,98,102,T,T+600000)


def path(prices,side=1):
    return [Event(Market(Quote(T+i*60000,1,x-.05,x+.05),80,120,(T+i*60000)//60000,1.,side)) for i,x in enumerate(prices,1)]


class ReplayTests(unittest.TestCase):
    def test_dynamic_vs_static(self):
        e=path([101,101.5,102.5,103,103.5,104,104,104,104,104])
        def pair(p,m):return Decision(PAIR,p.revision,.5,3.) if p.revision==1 else keep(p,m)
        a,b=replay(P,e,K,keep),replay(P,e,K,pair)
        self.assertEqual(a.reason,'target');self.assertEqual(b.reason,'target');self.assertEqual(b.updates,1);self.assertGreater(b.position.sl,P.entry);self.assertGreater(b.net_bps,a.net_bps)
        e=path([101,101.5,100,99,98,97,97,97,97,97]);a,b=replay(P,e,K,keep),replay(P,e,K,pair);self.assertLess(a.net_bps,0);self.assertEqual(b.reason,'stop');self.assertGreater(b.net_bps,a.net_bps)
        # Stop gap still loses money despite a nominal profit-lock stop.
        self.assertLess(b.net_bps,0)
        s=replace(P,side=-1,sl=102,tp=98);e=path([99,98.5,97.5,97,96.5,96,96,96,96,96],-1);b=replay(s,e,K,pair);self.assertEqual(b.updates,1);self.assertLess(b.position.sl,s.entry);self.assertGreater(b.net_bps,replay(s,e,K,keep).net_bps)

    def test_extension_can_hurt(self):
        e=path([101,102.5,101,100,99,97,97,97,97,97])
        def pair(p,m):return Decision(PAIR,p.revision,.5,3.) if p.revision==1 else keep(p,m)
        a,b=replay(P,e,K,keep),replay(P,e,K,pair)
        self.assertGreater(a.net_bps,0);self.assertLess(b.net_bps,a.net_bps)
        best,_=teacher(P,e,K,(.5,),(3.,));self.assertEqual(best[0].action,KEEP)
        e=path([101,101.5,102,102.5,103,103.5,104,104.5,105,105.5])
        b=replay(P,e,K,lambda p,m:Decision(PAIR,p.revision,.5,3.));self.assertEqual(b.updates,9);self.assertEqual(b.position.revision,10);self.assertEqual(b.reason,'deadline')
        e=[replace(x,market=replace(x.market,trend=-1)) for x in e]
        b=replay(P,e,K,pair);self.assertEqual(b.updates,0);self.assertGreater(b.rejected,0)

    def test_ack_and_revision(self):
        e=path([101]*10)
        def pair(p,m):return Decision(PAIR,p.revision,.5,3.) if p.revision==1 else keep(p,m)
        for ack in ('reject','unknown'):
            q=[replace(e[0],ack=ack),*e[1:]];r=replay(P,q,K,pair)
            if ack=='unknown':self.assertIsNone(r.net_bps);self.assertIsNone(r.close_ms);self.assertEqual(r.reason,'reconcile')
            else:self.assertEqual(r.updates,1);self.assertEqual(r.rejected,1)
        r=replay(P,e,K,lambda p,m:Decision(PAIR,1,.5,3.));self.assertEqual(r.updates,1);self.assertEqual(r.rejected,8)
        r=replay(P,e,K,lambda p,m:Decision(PAIR,p.revision,4.,3.));self.assertEqual(r.updates,0);self.assertEqual(r.rejected,9)
        r=replay(P,e,K,lambda p,m:Decision(EXTEND,p.revision,0.,3.));self.assertEqual(r.position.sl,P.sl);self.assertEqual(r.updates,1)

    def test_guard_and_causal_order(self):
        e=path([103]*10)
        def never(p,m):raise AssertionError('policy called after target')
        self.assertEqual(replay(P,e,K,never).reason,'target')
        e=path([101]*10);q=[replace(e[0],market=replace(e[0].market,halted=True)),*e[1:]];self.assertEqual(replay(P,q,K,never).reason,'halt')
        q=[replace(e[0],market=replace(e[0].market,lower=101)),*e[1:]];self.assertEqual(replay(P,q,K,never).reason,'band')
        for q in (e[:-1],e[:1]+e[2:],e[:1]+e):
            with self.assertRaises(ValueError):replay(P,q,K,keep)
        self.assertEqual(replay(P,e,K,lambda p,m:Decision(CLOSE,p.revision)).reason,'consultant')

    def test_teacher(self):
        e=path([101,101.5,102.5,103,103.5,104,104,104,104,104]);best,all_=teacher(P,e,K,(.5,1.),(2.,3.));self.assertIn(best[0].action,(EXTEND,PAIR));self.assertGreater(best[1],all_[0][1]);self.assertEqual(best[1],max(v for _,v in all_))
        e=path([101,99,98,97,97,97,97,97,97,97]);best,all_=teacher(P,e,K,(.5,1.),(2.,3.));self.assertEqual(best[0].action,CLOSE);self.assertTrue(any(v<0 for _,v in all_))
        q=[replace(e[0],ack='unknown'),*e[1:]];self.assertEqual(len(teacher(P,q,K,(.5,),(3.,))[1]),2)
        self.assertIsNone(teacher(P,path([103]*10),K,(.5,),(3.,)))

if __name__=='__main__':unittest.main()
