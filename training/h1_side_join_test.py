import datetime as dt
import unittest
from h1_side_join import audit

S=28401120
E=S+101*60
CAL=dict(identity=1,start=S,end=E,sessions=[[S,E]])
FMT='%Y-%m-%d %H:%M:%S'


def side(price, omit=(), duplicate=False, zero=False):
    rows=['Etc/UTC,Open,High,Low,Close,Volume']
    for i in range(101):
        if i in omit: continue
        t=dt.datetime.fromtimestamp((S+i*60)*60,dt.timezone.utc).strftime(FMT)
        row=f'{t},{price},{price},{price},{price},{0 if zero and i==0 else 1}'
        rows.append(row)
        if duplicate and i==0: rows.append(row)
    return ('\n'.join(rows)+'\n').encode()


class Tests(unittest.TestCase):
    def run_audit(self,b,a): return audit(b,a,CAL,S,E,'EURUSD',FMT)
    def test_101(self):
        r=self.run_audit(side(1),side(1.001))
        self.assertEqual(r['paired_h1'],101)
        self.assertTrue(r['structural_pass'])
        self.assertFalse(r['execution_qualified'])
    def test_missing_ask(self):
        r=self.run_audit(side(1),side(1.001,omit=(20,)))
        self.assertEqual(r['paired_h1'],100)
        self.assertEqual(r['missing_ask'],[S+20*60])
        self.assertFalse(r['structural_pass'])
    def test_duplicate(self):
        with self.assertRaises(ValueError): self.run_audit(side(1,duplicate=True),side(1.001))
    def test_crossed(self):
        self.assertEqual(len(self.run_audit(side(2),side(1))['crossed']),101)
    def test_identical(self):
        self.assertIn('IDENTICAL_FILE_HOLD',self.run_audit(side(1),side(1))['blockers'])
    def test_zero_volume(self):
        self.assertEqual(self.run_audit(side(1,zero=True),side(1.001))['paired_h1'],100)


if __name__=='__main__': unittest.main()
