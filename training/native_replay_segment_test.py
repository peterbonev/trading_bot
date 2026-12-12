import hashlib
import io
import unittest
from anonymous_stream import MAGIC, RECORD, records
from calendar_corpus import Calendar
from native_replay_segment import extract

class SegmentTest(unittest.TestCase):
    def setUp(self):
        self.rows=[(1,99*60000,1.,2.),(2,100*60000+10,1.,2.),
                   (3,100*60000+20,2.,3.),(4,100*60000+20,3.,4.),
                   (5,101*60000+10,4.,5.),(6,102*60000,5.,6.)]
        self.cal=Calendar(7,99,104,((99,103),))
    def run_segment(self,rows=None,alter=None,**kwargs):
        raw=MAGIC+b''.join(RECORD.pack(*r) for r in (self.rows if rows is None else rows))
        receipt=dict(schema='TBQSEQ01',provider='dukascopy',source='dukascopy',
                     symbol='EURUSD',count=len(self.rows if rows is None else rows),
                     stream_sha256=hashlib.sha256(raw).hexdigest())
        if alter:receipt.update(alter)
        args=dict(calendar_sha256='a'*64,start=100,end=102,
                  entry_parent_sequence=3,max_gap_ms=60000,basis='midpoint',
                  source_id=1,instrument_id=2)
        args.update(kwargs)
        sink=io.BytesIO()
        out=extract(io.BytesIO(raw),sink,receipt,self.cal,**args)
        return sink.getvalue(),out
    def test_exact_window(self):
        raw,out=self.run_segment()
        self.assertEqual(list(records(io.BytesIO(raw))),
                         [(i-1,t,b,a) for i,t,b,a in self.rows[1:5]])
        self.assertEqual(out['parent_first_sequence'],2)
        self.assertEqual(out['parent_last_sequence'],5)
        self.assertEqual(out['parent_entry_sequence'],3)
        self.assertEqual(out['plan']['entry_sequence'],2)
        self.assertEqual(out['plan']['expected_rows'],4)
        self.assertEqual(out['stream_sha256'],hashlib.sha256(raw).hexdigest())
        self.assertFalse(out['execution_qualified'])
    def test_receipt_mismatch(self):
        for bad in ({'count':7},{'stream_sha256':'0'*64},{'source':'mixed'}):
            with self.assertRaises(ValueError):self.run_segment(alter=bad)
    def test_gap(self):
        with self.assertRaises(ValueError):self.run_segment(max_gap_ms=59900)
        rows=[r for r in self.rows if r[0]!=5]
        rows=[(i+1,*r[1:]) for i,r in enumerate(rows)]
        with self.assertRaises(ValueError):self.run_segment(rows=rows)
    def test_wrong_entry(self):
        for seq in (1,5,6):
            with self.assertRaises(ValueError):self.run_segment(entry_parent_sequence=seq)
    def test_closure_and_bad_tail(self):
        with self.assertRaises(ValueError):self.run_segment(end=104)
        bad=self.rows.copy();bad[-1]=(6,bad[-1][1],6.,5.)
        with self.assertRaises(ValueError):self.run_segment(rows=bad)

if __name__=='__main__':unittest.main()
