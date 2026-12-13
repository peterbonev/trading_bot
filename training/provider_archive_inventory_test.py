import datetime as dt
import tempfile
import unittest
from pathlib import Path
from archive_receipt_review import canonical, sha
from provider_archive_inventory import expected, scan, minute, UTC


def planner(p,s,**params):
    return 'https://example.invalid/'+p+'/'+s+'/'+params['start']+'/'+str(params['hour'])+'/'+str(params['week'])


def t(y,m,d,h=0):return minute(dt.datetime(y,m,d,h,tzinfo=UTC))


class Test(unittest.TestCase):
    def setUp(self):
        self.start=t(2024,1,1);self.end=self.start+180
        self.cal=dict(identity=1,start=self.start,end=self.end,sessions=[[self.start,self.start+60],[self.start+120,self.end]])
        self.units=expected('dukascopy','EURUSD',self.cal,self.start,self.end,planner)
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.profile=dict(provider='dukascopy',symbol='EURUSD',divisor=100000)

    def receipt(self,i,raw=b'archive',stamp=1,local=False):
        u=self.units[i];h=sha(raw);folder=self.root/'dukascopy'/'EURUSD'/h
        folder.mkdir(parents=True,exist_ok=True);(folder/'raw.bin').write_bytes(raw)
        r=dict(provider='dukascopy',symbol='EURUSD',lineage='dukascopy',sha256=h,bytes=len(raw),
               retrieved_ns=stamp,execution_qualified=False,parameters=u['parameters'],
               request='local-import:archive' if local else u['request'])
        path=folder/f'receipt-{stamp}.json';path.write_bytes(canonical(r));return path,r

    def audit(self):return scan(self.root,'dukascopy','EURUSD',self.units,'dukascopy',planner,self.profile)

    def test_calendar_closure_not_requested(self):
        self.assertEqual([x['start'] for x in self.units],[self.start,self.start+120])

    def test_month_fixed_est(self):
        a=t(2024,2,1,4);b=a+120
        cal=dict(identity=1,start=a,end=b,sessions=[[a,b]])
        u=expected('histdata','EURUSD',cal,a,b,planner)
        self.assertEqual([x['parameters']['start'] for x in u],['2024-01-01','2024-02-01'])
        self.assertEqual(u[1]['start'],a+60)

    def test_iso_week_cross_year(self):
        a=t(2024,12,30);b=a+60
        cal=dict(identity=1,start=a,end=b,sessions=[[a,b]])
        self.assertEqual(expected('fxcm','EURUSD',cal,a,b,planner)[0]['parameters']['start'],'2025-01-01')

    def test_missing_and_complete(self):
        self.receipt(0);r=self.audit();self.assertEqual(r['counts']['MISSING'],1);self.assertEqual(r['archives'],[])
        self.receipt(1,stamp=2);r=self.audit();self.assertEqual(r['status'],'REQUEST_INVENTORY_PASS')
        self.assertEqual(len(r['archives']),2);self.assertFalse(r['training_qualified'])

    def test_bar_receipt_ignored(self):
        path,r=self.receipt(0);r['parameters']=dict(kind='bar',year=2024,month=1,side='bid')
        path.write_bytes(canonical(r));self.assertFalse(self.audit()['errors'])
        self.assertEqual(self.audit()['counts']['MISSING'],2)

    def test_conflict(self):
        self.receipt(0);self.receipt(0,raw=b'other',stamp=2);self.receipt(1,stamp=3)
        self.assertEqual(self.audit()['counts']['CONFLICT'],1)

    def test_corruption(self):
        p,_=self.receipt(0);(p.parent/'raw.bin').write_bytes(b'changed')
        self.assertTrue(self.audit()['errors'])

    def test_local_requires_review(self):
        path,r=self.receipt(0,local=True);self.receipt(1,stamp=2)
        self.assertEqual(self.audit()['counts']['IMPORT_REVIEW_HOLD'],1)
        e=b'declared review';v=dict(schema='TBIMPORTREVIEW01',receipt_sha256=sha(canonical(r)),raw_sha256=r['sha256'],
              provider='dukascopy',symbol='EURUSD',original_request=self.units[0]['request'],evidence_sha256=sha(e),terms_reviewed=True)
        path.with_name('review-1.json').write_bytes(canonical(v));path.with_name('evidence-1.bin').write_bytes(e)
        self.assertEqual(self.audit()['status'],'REQUEST_INVENTORY_PASS')
        path.with_name('evidence-1.bin').write_bytes(b'changed');self.assertTrue(self.audit()['errors'])


if __name__=='__main__':unittest.main()
