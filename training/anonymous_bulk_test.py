import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from anonymous_bulk import hourly, monthly, run, validate, retry_after

class BulkTest(unittest.TestCase):
    def test_plans(self):
        self.assertEqual(len(list(hourly("EURUSD","2024-01-01","2024-01-02"))),48)
        self.assertEqual(len(list(monthly("EURUSD","2023-12-01","2024-02-01"))),3)
        j=next(hourly("EURUSD","2024-01-01","2024-01-01"))
        self.assertEqual(validate(j),j)
        with self.assertRaises(ValueError):validate(dict(j,provider="biquote"))
    def test_resume_and_gap(self):
        jobs=list(hourly("EURUSD","2024-01-01","2024-01-01"))[:3]
        now=[1700000000.];calls=[]
        def fetch(url,data,headers):
            calls.append(now[0]);return b"fixture"
        def sleep(s):now[0]+=s
        with tempfile.TemporaryDirectory() as root:
            a=run(root,jobs,terms_reviewed=True,max_jobs=2,fetch=fetch,clock=lambda:now[0],sleep=sleep)
            self.assertEqual([x["status"] for x in a],["DONE","DONE"])
            b=run(root,jobs,terms_reviewed=True,fetch=fetch,clock=lambda:now[0],sleep=sleep)
            self.assertEqual([x["status"] for x in b],["SKIP_DONE","SKIP_DONE","DONE"])
            self.assertEqual(calls,[1700000000.,1700000001.,1700000002.])
    def test_block(self):
        jobs=list(hourly("EURUSD","2024-01-01","2024-01-01"))[:2]
        def fetch(url,data,headers):raise HTTPError(url,429,"rate",{"Retry-After":"120"},None)
        with tempfile.TemporaryDirectory() as root:
            kw=dict(terms_reviewed=True,fetch=fetch,clock=lambda:1700000000.,sleep=lambda _:None)
            self.assertEqual([x["status"] for x in run(root,jobs,**kw)],["HOLD","PROVIDER_HOLD"])
            self.assertEqual([x["status"] for x in run(root,jobs,**kw)],["SKIP_HOLD","PROVIDER_HOLD"])
        self.assertEqual(retry_after("120",100),220)
if __name__=="__main__":unittest.main()
