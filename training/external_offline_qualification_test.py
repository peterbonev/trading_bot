import hashlib
import tempfile
import unittest
import zipfile
from pathlib import Path
from binance_offline_qualification import HEADER, archive_rows, coverage, settled_cost
from bigdata_vintages import capture, history, event_context
from external_research_feeds import utc_ms

class BinanceOffline(unittest.TestCase):
    def archive(self,root,rows):
        p=Path(root)/'XAUUSDT-bookTicker-2026-01-02.zip'
        with zipfile.ZipFile(p,'w') as z:
            z.writestr(p.stem+'.csv',','.join(HEADER)+'\n'+'\n'.join(rows)+'\n')
        return p,hashlib.sha256(p.read_bytes()).hexdigest()
    def test_archive(self):
        with tempfile.TemporaryDirectory() as d:
            p,h=self.archive(d,['1,100,2,101,3,1000,1001','2,101,2,102,3,1002,1003'])
            x=list(archive_rows(p,h,'XAUUSDT',1000,2000))
            self.assertEqual(len(x),2)
            self.assertEqual(x[0]['event_ms'],1001)
            with self.assertRaises(ValueError):list(archive_rows(p,'0'*64,'XAUUSDT',1000,2000))
    def test_no_repair(self):
        with tempfile.TemporaryDirectory() as d:
            p,h=self.archive(d,['2,100,2,101,3,1002,1003','1,100,2,101,3,1000,1001'])
            with self.assertRaises(ValueError):list(archive_rows(p,h,'XAUUSDT',1000,2000))
    def test_coverage(self):
        h=3600000
        sessions=[(h,52*h),(53*h,103*h)]
        rows=[dict(symbol='XAUUSDT',event_ms=i*h) for i in range(1,103) if i!=52]
        self.assertTrue(coverage(rows,sessions,h)['diagnostic_pass'])
        self.assertFalse(coverage(rows[:-1],sessions,h)['diagnostic_pass'])
        self.assertFalse(coverage(rows,sessions,h)['training_qualified'])
    def test_funding(self):
        rows=[dict(symbol='XAUUSDT',fundingTime=2000,markPrice='105',fundingRate='0.001')]
        x=settled_cost('LONG','2','100','110',1000,3000,'0.001','0.001',[2000],rows,'XAUUSDT')
        self.assertEqual(x['net_usdt'],'19.370')
        y=settled_cost('SHORT','2','110','100',1000,3000,'0.001','0.001',[2000],rows,'XAUUSDT')
        self.assertEqual(y['net_usdt'],'19.790')
        with self.assertRaises(ValueError):settled_cost('LONG','2','100','110',1000,3000,'0.001','0.001',[2000],[],'XAUUSDT')
        with self.assertRaises(ValueError):settled_cost('LONG','2','100','110',1000,3000,'0.001','0.001',[3000],rows,'XAUUSDT')

class BigdataVintage(unittest.TestCase):
    def event(self):
        return dict(date='2026-01-02T13:30:00Z',country='US',impact='HIGH',name='Payrolls',
                    potency='K',consensus=180)
    def test_asof(self):
        with tempfile.TemporaryDirectory() as d:
            e=self.event()
            a=capture(d,{'events':[e]},'2026-01-02T13:00:00Z','bigdata','one')
            e.update(actual=200,surprise=11.1,surprise_unit='%')
            b=capture(d,{'events':[e]},'2026-01-02T13:31:00Z','bigdata','two',a)
            t=utc_ms('2026-01-02T13:15:00Z')
            rows=history(d,b,t)
            self.assertIsNone(rows[0]['actual'])
            self.assertEqual(event_context(rows,t,3600000)['upcoming_count'],1)
            t=utc_ms('2026-01-02T13:32:00Z')
            self.assertEqual(history(d,b,t)[0]['actual'],200000)
            self.assertEqual(event_context(history(d,b,t),t,3600000)['released_count'],1)
            (Path(d)/(a+'.json')).write_text('{}')
            with self.assertRaises(ValueError):history(d,b,t)
    def test_withheld(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):capture(d,{'events':[],'withheld_data':[{}]},
                '2026-01-02T13:00:00Z','bigdata','one')

if __name__=='__main__':unittest.main()
