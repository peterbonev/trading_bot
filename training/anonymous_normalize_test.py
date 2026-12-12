import json
import unittest
from anonymous_normalize import candles,references,causal_reference,BAR_PROVIDERS,REFERENCE_PROVIDERS

MAP=dict(timestamp="t",open="o",high="h",low="l",close="c")
RAW=b"t,o,h,l,c\n2024-01-01T10:00:00Z,10,12,9,11\n2024-01-01T10:05:00Z,11,13,10,12\n"
def bar(p="forexsb",raw=RAW,**kw):
    args=dict(symbol="EURUSD",upstream="dukascopy",basis="bid",minutes=5,fields=MAP,timestamp_kind="start")
    args.update(kw);return candles(p,raw,**args)
class NormalizeTest(unittest.TestCase):
    def test_bar(self):
        r=bar();self.assertEqual(len(r),2);self.assertEqual(r[0].end_ms,r[1].start_ms)
        self.assertFalse(r[0].execution_qualified)
        self.assertEqual(len(BAR_PROVIDERS),9)
    def test_geometry_and_timezone(self):
        with self.assertRaises(ValueError):bar(raw=RAW.replace(b"10,12,9,11",b"10,8,9,11"))
        with self.assertRaises(ValueError):bar(raw=RAW.replace(b"Z,",b","))
        with self.assertRaises(ValueError):bar(raw=RAW.replace(b"10:05",b"10:00"))
        with self.assertRaises(ValueError):bar("evtradelabs",upstream="other")
    def test_synthetic(self):
        with self.assertRaises(ValueError):bar("candl")
        self.assertTrue(bar("candl",synthetic=True)[0].synthetic)
    def test_reference(self):
        r=references("fred",b"date,value\n2024-01-01,2\n2024-01-02,.\n2024-01-03,-1\n",series="DGS10",unit="percent",period_field="date",value_field="value")
        self.assertEqual(len(r),2);self.assertEqual(r[1].value,-1)
        self.assertFalse(causal_reference(r[0],10**15))
        self.assertEqual(len(REFERENCE_PROVIDERS),8)
if __name__=="__main__":unittest.main()
