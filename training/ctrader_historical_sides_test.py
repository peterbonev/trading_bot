"""Synthetic cTrader historical-side tests; no account or network."""
import unittest
from ctrader_historical_sides import scope,requests,subdivide,decode,audit,HOUR,MINUTE,WEEK

class Historical(unittest.TestCase):
    def setUp(self):
        self.i=scope('fixture_broker','demo','fixture','XAUUSD',7,2)
        self.a=HOUR*500000
        self.b=self.a+102*HOUR
        self.cal=dict(start=self.a//MINUTE,end=self.b//MINUTE,
                      sessions=[[self.a//MINUTE,self.b//MINUTE]])
    def page(self,req,skip=None):
        rows=[]
        p=10000000+(1000 if req['type']=='ASK' else 0)
        ts=[t for t in range(req['fromTimestamp'],req['toTimestamp']+1,MINUTE) if t!=skip]
        last=0
        for t in reversed(ts):
            rows.append(dict(timestamp=t if not last else t-last,tick=p))
            last=t
        return dict(ctidTraderAccountId=1,hasMore=False,tickData=rows)
    def test_requests(self):
        rs=list(requests(self.i,self.a,self.a+WEEK+1))
        self.assertEqual(len(rs),4)
        self.assertEqual(rs[0]['toTimestamp']+1,rs[2]['fromTimestamp'])
        x,y=subdivide(rs[0]);self.assertEqual(x['toTimestamp']+1,y['fromTimestamp'])
    def test_decode(self):
        q=next(requests(self.i,self.a,self.b));r=self.page(q)
        self.assertEqual(decode(self.i,q,r,1)[0],(self.a,10000000))
        r['hasMore']=True
        with self.assertRaises(ValueError):decode(self.i,q,r,1)
    def test_h1(self):
        pages=[(q,self.page(q)) for q in requests(self.i,self.a,self.b)]
        x=audit(self.i,pages,self.cal,self.a,self.b,1)
        self.assertEqual(x['paired_h1'],102)
        self.assertEqual(x['counts'],{'BID':6120,'ASK':6120})
        self.assertFalse(x['execution_qualified'])
    def test_missing(self):
        pages=[(q,self.page(q,self.a if q['type']=='ASK' else None)) for q in requests(self.i,self.a,self.b)]
        self.assertEqual(audit(self.i,pages,self.cal,self.a,self.b,1)['status'],'HOLD')
    def test_scope_and_precision(self):
        q=next(requests(self.i,self.a,self.b));r=self.page(q)
        with self.assertRaises(ValueError):decode(self.i,q,r,2)
        r['tickData'][0]['tick']+=1
        with self.assertRaises(ValueError):decode(self.i,q,r,1)
    def test_gap(self):
        q=next(requests(self.i,self.a,self.b))
        with self.assertRaises(ValueError):audit(self.i,[(q,self.page(q))],self.cal,self.a,self.b,1)

if __name__=='__main__':unittest.main()
