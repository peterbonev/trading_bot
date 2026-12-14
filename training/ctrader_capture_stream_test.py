import json
import tempfile
import unittest
from pathlib import Path
from ctrader_historical_sides import scope, requests, audit, pin, HOUR, MINUTE
from ctrader_capture_review import verify
from ctrader_capture_stream import build, sha
from ctrader_quote_state import ROW


class CaptureStream(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)/'capture';self.root.mkdir()
        self.output=self.root.parent/'stream'
    def fixture(self, tie=False, hours=101):
        identity=scope('fixture','demo','alias','XAUUSD',7,2)
        a=400000*HOUR;b=a+hours*HOUR
        cal=dict(start=a//MINUTE,end=b//MINUTE,sessions=[[a//MINUTE,b//MINUTE]])
        self.start=a
        pages=[]
        def write(name,obj):
            (self.root/name).write_text(json.dumps(obj))
        for i,req in enumerate(requests(identity,a,b),1):
            ask=req['type']=='ASK';offset=int(ask and not tie)*1000
            times=list(range(a+offset,b,MINUTE))[::-1]
            p=200000000+int(ask)*1000
            res=dict(ctidTraderAccountId=1,hasMore=False,tickData=[dict(timestamp=t if j==0 else t-times[j-1],tick=p) for j,t in enumerate(times)])
            pages.append((req,res))
            write(f'page-{i:06d}.json',dict(request=req,response=dict(payloadType=2146,clientMsgId=str(i),payload=res),sent_ns=i,received_ns=i))
        write('scope.json',dict(identity=identity,start=a,end=b,budget=len(pages),calendar=cal))
        write('result.json',dict(attempts=len(pages),accepted=len(pages),training_qualified=False,report=audit(identity,pages,cal,a,b,1)))
        return pin(verify(self.root,1))
    def test_build(self):
        p=self.fixture();r=build(self.root,1,p,60000,60000,self.output)
        self.assertEqual(r['diagnostic']['paired_h1'],101)
        raw=(self.output/'quotes.tbq').read_bytes();self.assertEqual(sha(raw),r['stream_sha256'])
        self.assertEqual((len(raw)-8)//ROW.size,12119)
        self.assertEqual(ROW.unpack_from(raw,8),(1,self.start+1000,2000.,2000.01))
        row=json.loads((self.output/'quotes.evidence.jsonl').read_text().splitlines()[0])
        self.assertEqual(row['bid_ms'],self.start);self.assertEqual(row['ask_ms'],self.start+1000)
        self.assertEqual(row['bid_ref'][1],6059);self.assertFalse(r['execution_qualified'])
    def test_ties(self):
        p=self.fixture(tie=True)
        with self.assertRaises(ValueError):build(self.root,1,p,60000,60000,self.output)
        self.assertFalse(self.output.exists())
    def test_wrong_pin(self):
        self.fixture()
        with self.assertRaises(ValueError):build(self.root,1,'0'*64,60000,60000,self.output)
    def test_insufficient_h1(self):
        p=self.fixture(hours=100)
        with self.assertRaises(ValueError):build(self.root,1,p,60000,60000,self.output)
    def test_stale(self):
        p=self.fixture()
        with self.assertRaises(ValueError):build(self.root,1,p,50000,60000,self.output)
    def test_existing(self):
        p=self.fixture();self.output.mkdir()
        with self.assertRaises(ValueError):build(self.root,1,p,60000,60000,self.output)


if __name__=='__main__':unittest.main()
