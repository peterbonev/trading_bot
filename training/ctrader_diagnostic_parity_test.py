import json
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest
from ctrader_diagnostic_parity import run, pin, digest, ROW


class Parity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp=tempfile.TemporaryDirectory();cls.addClassCleanup(tmp.cleanup);cls.work=Path(tmp.name)
        root=Path(__file__).resolve().parent
        if not (root/'include').is_dir():root=root.parent
        cls.m1=cls.work/'m1';cls.h1=cls.work/'h1';flags=['cc','-std=c11','-O2','-Wall','-Wextra','-Wpedantic','-Werror','-ffp-contract=off']
        subprocess.run(flags+['-I'+str(root/'include'),str(root/'tests/integration/real_quote_parity_dump.c'),str(root/'src/market/quote_stream.c'),str(root/'src/market/quote.c'),'-lm','-o',str(cls.m1)],check=True)
        subprocess.run(flags+[str(root/'tests/integration/real_h1_parity_dump.c'),'-lm','-o',str(cls.h1)],check=True)
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.p=Path(tmp.name)
        start=24000000;end=start+101*60;self.cal=self.p/'calendar.json';cal=dict(start=start,end=end,sessions=[[start,end]])
        self.cal.write_text(json.dumps(cal));self.stream=self.p/'quotes.tbq';self.side=self.p/'quotes.evidence.jsonl';self.report=self.p/'report.json'
        self.raw=bytearray(b'TBQSEQ01');seq=0;side=[];bid=200000000;ask=bid+1000;bt=start*60000;at=bt+1000
        for m in range(start,end):
            for offset in (0,1000):
                t=m*60000+offset
                if offset==0:bid=200000000+(m%10)*1000;bt=t
                else:ask=bid+2000;at=t
                if m==start and offset==0:continue
                seq+=1;self.raw.extend(ROW.pack(seq,t,bid/100000,ask/100000));side.append(dict(sequence=seq,timestamp_ms=t,bid=bid,ask=ask,bid_ms=bt,ask_ms=at))
        self.stream.write_bytes(self.raw);self.side.write_text(''.join(json.dumps(x)+'\n' for x in side))
        self.r=dict(schema='TBCTRADERSTATESTREAM01',status='RECONSTRUCTED_STREAM_DIAGNOSTIC_ONLY',source_authenticated=False,execution_qualified=False,training_qualified=False,production_qualified=False,stream_sha256=digest(self.stream),sidecar_sha256=digest(self.side),calendar_sha256=pin(cal),start_ms=start*60000,end_ms=end*60000,gap_ms=60000,diagnostic=dict(paired_h1=101,quotes=seq));self.save()
    def save(self):self.report.write_text(json.dumps(self.r))
    def pins(self):return {k:digest(v) for k,v in dict(report=self.report,stream=self.stream,sidecar=self.side,calendar=self.cal,m1=self.m1,h1=self.h1).items()}
    def run_parity(self):return run(self.p,self.cal,self.m1,self.h1,self.pins())
    def test_native(self):
        r=self.run_parity();self.assertEqual(r['quotes'],12119);self.assertEqual([x['bars'] for x in r['m1']],[6060]*3);self.assertEqual(r['paired_h1'],101);self.assertFalse(r['training_qualified'])
    def test_pin(self):
        p=self.pins();self.side.write_bytes(b'changed')
        with self.assertRaises(ValueError):run(self.p,self.cal,self.m1,self.h1,p)
    def test_admission_flag(self):
        self.r['training_qualified']=True;self.save()
        with self.assertRaises(ValueError):self.run_parity()
    def test_missing_minute(self):
        rows=list(ROW.iter_unpack(self.raw[8:]));m=rows[5][1]//60000;rows=[x for x in rows if x[1]//60000!=m]
        self.stream.write_bytes(b'TBQSEQ01'+b''.join(ROW.pack(i,*x[1:]) for i,x in enumerate(rows,1)));self.r['stream_sha256']=digest(self.stream);self.r['diagnostic']['quotes']=len(rows);self.save()
        with self.assertRaises(ValueError):self.run_parity()
    def test_calendar(self):
        self.r['calendar_sha256']='0'*64;self.save()
        with self.assertRaises(ValueError):self.run_parity()

if __name__=='__main__':unittest.main()
