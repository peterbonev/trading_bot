import json
import tempfile
import unittest
from decimal import Decimal as D
from pathlib import Path
from tick_validation import AsOf, compare, decode_ctrader, load_dukascopy, load_pepperstone, integer


def wire(*pairs):
    return [dict(timestamp=t,tick=p) for t,p in pairs]


def side(*pairs):
    return [(t,D(str(p))) for t,p in pairs]


class TickTests(unittest.TestCase):
    def test_cumulative_deltas(self):
        self.assertEqual(decode_ctrader(wire((1300,1234567),(-200,1234000),(-100,1230000)),1000,1400,3),side((1000,'12.300'),(1100,'12.340'),(1300,'12.346')))
    def test_equal_timestamp_keeps_order(self):
        self.assertEqual(decode_ctrader(wire((1300,1200000),(0,1100000)),1000,1400,2),side((1300,11),(1300,12)))
    def test_positive_delta(self):
        with self.assertRaises(ValueError): decode_ctrader(wire((1300,100000),(1,100000)),1000,1400,2)
    def test_outside_window(self):
        with self.assertRaises(ValueError): decode_ctrader(wire((1300,100000),(-301,100000)),1000,1400,2)
    def test_exclusive_end(self):
        with self.assertRaises(ValueError): decode_ctrader(wire((1400,100000)),1000,1400,2)
    def test_bad_price(self):
        with self.assertRaises(ValueError): decode_ctrader(wire((1300,0)),1000,1400,2)
    def test_bad_digits(self):
        with self.assertRaises(ValueError): decode_ctrader([],1000,1400,-1)
    def test_integer_validation(self):
        for val in (True,1.1,'1.2','--1'):
            with self.assertRaises(ValueError): integer(val)
    def test_no_future_quote(self):
        a=AsOf((side((1000,10),(1200,12)),side((1100,11))))
        self.assertEqual(a.at(1050,1000),(None,'missing'))
        self.assertEqual(a.at(1150,1000)[0].bid,D(10))
    def test_side_age_not_latest_event_age(self):
        a=AsOf((side((1000,10),(2000,10)),side((1000,11))))
        self.assertEqual(a.at(2000,500),(None,'stale'))
    def test_crossed_recovery(self):
        a=AsOf((side((1000,10),(1100,12)),side((1000,11),(1200,13))))
        self.assertEqual(a.at(1100,500),(None,'crossed'))
        self.assertEqual(a.at(1200,500)[1],'ok')
    def test_equal_timestamp_latest_side(self):
        a=AsOf((side((1000,10),(1000,11)),side((1000,12))))
        self.assertEqual(a.at(1000,0)[0].bid,D(11))
    def test_unsorted_side(self):
        with self.assertRaises(ValueError): AsOf((side((1001,10),(1000,10)),[]))
    def test_coverage_and_no_future(self):
        ref=(side((1000,99),(2000,99)),side((1000,101),(2000,101)))
        b=(side((1100,100)),side((1100,102)))
        r=compare(ref,b,1000,3000,500,700)
        self.assertEqual((r['grid_points'],r['matched_points']),(4,1))
        self.assertEqual(r['signed_mid_deviation_bps']['p50'],100.)
        self.assertFalse(r['qualified'])
    def test_no_overlap(self):
        r=compare(([],[]),([],[]),1000,2000)
        self.assertEqual(r['matched_points'],0)
        self.assertIsNone(r['absolute_mid_deviation_bps']['p99'])
    def test_grid_size_guard(self):
        with self.assertRaises(ValueError): compare(([],[]),([],[]),0,2000001,1)
    def test_load_dukascopy(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'q.csv';p.write_text('epoch_ms,bid,ask,bid_volume,ask_volume\n1000,10,11,0,1\n1100,11,12,2,3\n')
            self.assertEqual(load_dukascopy(p,1000,1200),(side((1000,10),(1100,11)),side((1000,11),(1100,12))))
            p.write_text(p.read_text()+'1050,10,11,0,1\n')
            with self.assertRaises(ValueError):load_dukascopy(p,1000,1200)
    def test_load_pepperstone(self):
        raw={'window_ms':[1000,1399],'symbols':{'XAUUSD':1},'specifications':[{'symbolId':1,'digits':2}],'ticks':{'XAUUSD':{'bid':wire((1200,1000000),(-200,990000)),'ask':wire((1200,1100000),(-200,1090000))}}}
        self.assertEqual(load_pepperstone(raw,'XAUUSD',1000,1400),(side((1000,'9.90'),(1200,10)),side((1000,'10.90'),(1200,11))))
        with self.assertRaises(ValueError):load_pepperstone(raw,'XAUUSD',1000,1401)
        raw['specifications'].append(raw['specifications'][0])
        with self.assertRaises(ValueError):load_pepperstone(raw,'XAUUSD',1000,1400)


if __name__ == '__main__': unittest.main()
