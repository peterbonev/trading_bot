import unittest
from decimal import Decimal as D
from itertools import combinations
from sequence import batches,states,first_touch,mark_bounds

def batch(b,a,paired=False,before=(100,102)):
    initial=(0,(before[0],),(before[1],),False)
    ev=[(1,(p,),(q,),False) for p,q in zip(b,a)] if paired else [(1,tuple(b),tuple(a),True)]
    return list(batches([initial,*ev],paired))[-1]

class Tests(unittest.TestCase):
    def test_paired_sequence(self):self.assertEqual([x[1][:2] for x in states(batch([100,98,105],[102,103,106],True),2)],[(100,102),(98,103),(105,106)])
    def test_async_grid(self):self.assertEqual(len(list(states(batch([99,98],[103,104]),2))),8)
    def test_stop_before_target(self):self.assertEqual(first_touch(batch([98,105],[103,106],True),2,1,99,104)['outcomes'],[('STOP',98)])
    def test_target_before_stop(self):self.assertEqual(first_touch(batch([105,98],[106,103],True),2,1,99,104)['outcomes'],[('TARGET',104)])
    def test_short(self):self.assertEqual(first_touch(batch([98,97],[104,99],True),2,-1,103,99)['outcomes'],[('STOP',104)])
    def test_async_fixed_side_order(self):self.assertEqual(first_touch(batch([98,105],[106],before=(100,107)),2,1,99,104)['outcomes'],[('STOP',98)])
    def test_crossed_unknown(self):self.assertEqual(first_touch(batch([105],[106]),2,1,99,104)['status'],'HOLD_INVALID_QUOTE')
    def test_stale(self):self.assertEqual(first_touch(batch([99],[]),0,1,98,104)['status'],'HOLD_INVALID_QUOTE')
    def test_no_exit(self):self.assertEqual(first_touch(batch([100],[103]),2,1,99,104)['outcomes'],[('NO_EXIT',None)])
    def test_timeout_side(self):self.assertEqual(first_touch(batch([],[103]),2,1,99,104,True)['outcomes'],[('NO_EXIT',None)])
    def test_timeout(self):self.assertEqual(first_touch(batch([100],[103]),2,1,99,104,True)['outcomes'],[('TIME',100)])
    def test_bounds(self):
        r=mark_bounds(batch([98,101],[103,104]),2,1,102,2,100,'.1');self.assertEqual((r['equity_min'],r['equity_max']),(D(92),D(98)))
    def test_short_bounds(self):
        r=mark_bounds(batch([98],[103,104]),2,-1,100,2,100,'.1');self.assertEqual((r['equity_min'],r['equity_max']),(D(92),D(96)))
    def test_scaled(self):
        r=mark_bounds(batch([9800,10100],[10300,10400],before=(10000,10200)),2,1,102,2,100,'.1',scale=100);self.assertEqual((r['equity_min'],r['equity_max']),(D(92),D(98)))
    def test_cap(self):
        with self.assertRaises(ValueError):list(states(batch([99,98],[103,104]),2,7))
    def test_invalid_price(self):
        with self.assertRaises(ValueError):list(batches([(1,(0,),(2,),False)],True))
    def test_unordered(self):
        with self.assertRaises(ValueError):list(batches([(2,(1,),(2,),False),(1,(1,),(2,),False)],True))
    def test_missing_side(self):self.assertEqual(first_touch(list(batches([(1,(100,),(),False)],False))[0],2,1,99,104)['status'],'HOLD_INVALID_QUOTE')
    def test_exhaustive_interleavings(self):
        # Independent brute force of all six side interleavings, no crossed states.
        for b in ([98,101],[101,98],[100,101]):
            for a in ([103,104],[104,103]):
                z=batch(b,a);expected=set()
                for bids in combinations(range(4),2):
                    i=j=0;hit=None
                    for k in range(4):
                        if k in bids:
                            p=b[i];i+=1
                            if p<=99:hit=('STOP',p);break
                            if p>=101:hit=('TARGET',101);break
                        else:j+=1
                    expected.add(hit or ('NO_EXIT',None))
                self.assertEqual(set(first_touch(z,2,1,99,101)['outcomes']),expected)
if __name__=='__main__':unittest.main()
