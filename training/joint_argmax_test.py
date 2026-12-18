import unittest
from dataclasses import replace
import numpy as np
from joint_argmax import (Quote, Policy, build_teacher, purged_block,
                          BUY, SELL, HOLD, STOP, TARGET, TIME)

T = 60000000
P = Policy(.01, .01, 1, 1, .2, 4, .2, 6, 1, .2, 60000)
A = (.5, 1., 2.)
B = (1., 2., 3.)


def path(delta):
    return [Quote(T+i*60000, 1, 99.95+delta*i, 100.05+delta*i) for i in range(61)]


def run(qs, **kw):
    args = dict(origin_ms=T, session_end_ms=T+3600000, atr_ratio=.01,
                stops=A, targets=B, policy=P)
    args.update(kw)
    return build_teacher(qs, **args)


class TestTeacher(unittest.TestCase):
    def test_both_directions(self):
        for slope, action in ((.1, BUY), (-.1, SELL)):
            r = run(path(slope))
            self.assertEqual(r.gains.shape, (2, 4, 3, 3))
            self.assertEqual(r.action, action)
            self.assertEqual(r.best_bps, np.max(r.gains[r.eligible]))
            self.assertTrue(np.all(r.gains[r.eligible & (r.gains <= 0)] <= 0))
            self.assertGreater(np.count_nonzero(r.eligible & (r.gains < 0)), 0)
            self.assertEqual(r.exit_reason[r.index], TARGET)
            self.assertFalse(r.gains.flags.writeable)

    def test_hold_and_cost(self):
        r = run(path(0))
        self.assertEqual(r.action, HOLD)
        self.assertIsNone(r.index)
        self.assertTrue(np.any(r.eligible))
        self.assertTrue(np.all(r.gains[r.eligible] < 0))
        q = path(.1)
        a, b = run(q), run(q, policy=replace(P, fee_bps=2))
        mask = a.eligible & b.eligible
        np.testing.assert_allclose(a.gains[mask]-b.gains[mask], 1, atol=1e-10)

    def test_gap_stop_and_target_cap(self):
        q = path(0)
        q[1] = replace(q[1], bid=94.95, ask=95.05)
        r = run(q)
        i = (0, 0, 0, 2)
        self.assertTrue(r.eligible[i])
        self.assertEqual(r.exit_reason[i], STOP)
        self.assertAlmostEqual(r.gains[i], 10000*(94.95-q[0].ask)/q[0].ask-2)
        j = (1, 0, 0, 2)
        self.assertEqual(r.exit_reason[j], TARGET)
        self.assertAlmostEqual(r.gains[j], 10000*(q[0].bid-r.target[j])/q[0].bid-2)

    def test_horizon_and_invalid_path(self):
        q = path(0)
        r = run(q[:16], session_end_ms=T+15*60000)
        self.assertFalse(r.eligible[:, 2:].any())
        self.assertEqual(r.target_end_ms, T+15*60000)
        self.assertEqual(r.exit_reason[0, 0, 0, 2], TIME)
        for bad in (q[:-1], q[:4]+q[5:], q[:1]+q, q[:2]+[replace(q[2], session=2)]+q[3:]):
            with self.assertRaises(ValueError):
                run(bad)
        with self.assertRaises(ValueError):
            run(q, atr_ratio=float('nan'))
        with self.assertRaises(ValueError):
            run(q, stops=(1, 1))

    def test_scale_and_fold(self):
        q = path(.1)
        r = run(q)
        s = run([replace(x, bid=x.bid*1000, ask=x.ask*1000) for x in q],
                policy=replace(P, tick=P.tick*1000, min_distance=P.min_distance*1000))
        # Floating point tick-boundary rounding can differ by one tick.
        self.assertEqual(r.action, s.action)
        self.assertLess(abs(r.best_bps-s.best_bps), 1.01)
        blocks = [(1, 100), (100, 200), (200, 300)]
        self.assertEqual(purged_block(101, 150, 199, blocks), 1)
        self.assertIsNone(purged_block(90, 150, 160, blocks))
        self.assertIsNone(purged_block(101, 150, 200, blocks))
        with self.assertRaises(ValueError):
            purged_block(1, 2, 3, [(1, 10), (9, 20)])


if __name__ == '__main__':
    unittest.main()
