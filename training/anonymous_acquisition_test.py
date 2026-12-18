"""Offline contracts for acquisition plans, no network requests."""
import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from anonymous_acquisition import REGISTRY, plan, acquire, store, import_archive

class AcquisitionTest(unittest.TestCase):
    def test_registry(self):
        self.assertEqual(len(REGISTRY),22)
        self.assertTrue(all(not p['execution_qualified'] for p in REGISTRY.values()))
        self.assertEqual(REGISTRY['evtradelabs']['lineage'],'dukascopy')
    def test_plans(self):
        cases=[
            ('dukascopy','EURUSD','datafeed.dukascopy.com'),
            ('histdata','EURUSD','www.histdata.com'),
            ('fxcm','EURUSD','tickdata.fxcorporate.com'),
            ('biquote','XAUUSD','biquote.io'),
            ('algospecial','XAUUSD','www.algospecial.com'),
            ('yahoo','EURUSD=X','yfinance:history'),
            ('frankfurter','EURUSD','api.frankfurter.dev'),
            ('ecb','D.USD.EUR.SP00.A','data-api.ecb.europa.eu'),
            ('boc','FXUSDCAD','bankofcanada.ca'),
            ('fred','DGS10','fred.stlouisfed.org'),
            ('bis','D.AU..','stats.bis.org'),
            ('cftc','COT','publicreporting.cftc.gov'),
            ('cboe','VIX','cdn.cboe.com'),
            ('fawaz','EUR','cdn.jsdelivr.net')]
        for p,s,host in cases:
            with self.subTest(p=p):
                self.assertIn(host,plan(p,s,'2024-01-01'))
        self.assertIn('/2024/00/01/00h_ticks.bi5',plan('dukascopy','EURUSD','2024-01-01'))
        for p in ('gain','forexite','stooq','forexsb'):
            with self.assertRaises(ValueError):plan(p,'EURUSD','2024-01-01')
    def test_form(self):
        with patch('anonymous_acquisition.get',side_effect=[b'<input id="tk" value="public-form-token">',b'PKfixture']) as fetch:
            url,raw=acquire('histdata','EURUSD','2024-01-01')
            self.assertEqual(raw,b'PKfixture')
            self.assertEqual(fetch.call_count,2)
            self.assertIn(b'datemonth=202401',fetch.call_args.args[1])
    def test_raw(self):
        with tempfile.TemporaryDirectory() as d:
            raw=b'fixture';p=Path(d)/'source.csv';p.write_bytes(raw)
            a=store(d,'dukascopy','EURUSD',raw,'fixture',{})
            b=import_archive(d,'forexsb','EURUSD',p,{})
            self.assertEqual(a['sha256'],hashlib.sha256(raw).hexdigest())
            self.assertEqual(a['sha256'],b['sha256'])
            self.assertFalse(b['execution_qualified'])
            self.assertEqual((Path(d)/'forexsb'/'EURUSD'/b['sha256']/'raw.bin').read_bytes(),raw)
            with self.assertRaises(ValueError):import_archive(d,'stooq','EURUSD',p,{})
if __name__=='__main__':unittest.main()
