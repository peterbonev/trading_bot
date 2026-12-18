import math
import unittest
from arima_teacher import fit_teacher
from joint_argmax import HORIZONS


class TestArima(unittest.TestCase):
    def test_constant_and_scaling(self):
        rows = [(60000*(i+1), 100*math.exp(.0002*i)) for i in range(100)]
        t = rows[-1][0]+100
        a = fit_teacher(rows, t)
        self.assertEqual(a.phi, 0.)
        for h, f in zip(HORIZONS, a.forecast_bps):
            self.assertAlmostEqual(f, 2*h, places=8)
        b = fit_teacher([(t, p*1000) for t, p in rows], t)
        for x, y in zip(a.forecast_bps, b.forecast_bps):
            self.assertAlmostEqual(x, y, places=8)
        flat = fit_teacher([(t, 100.) for t, _ in rows], t)
        self.assertEqual(flat.forecast_bps, (0.,)*4)

    def test_recover_ar(self):
        logp, ret = math.log(100), 10.
        rows = [(60000, math.exp(logp))]
        for i in range(1, 100):
            ret = 1+.7*ret
            logp += ret/10000
            rows.append(((i+1)*60000, math.exp(logp)))
        a = fit_teacher(rows, rows[-1][0])
        self.assertAlmostEqual(a.phi, .7, places=8)
        self.assertAlmostEqual(a.intercept, 1., places=8)
        self.assertLess(a.residual_variance, 1e-16)

    def test_causality_and_gaps(self):
        rows = [(60000*(i+1), 100.) for i in range(100)]
        t = rows[-1][0]
        for bad in (rows[:-1], rows[:3]+rows[4:], rows+[(t+60000, 101.)], rows[-10:], rows[:5]+[(rows[5][0], float('nan'))]+rows[6:]):
            with self.assertRaises(ValueError):
                fit_teacher(bad, t)


if __name__ == '__main__':
    unittest.main()
