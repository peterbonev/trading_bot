import hashlib
import unittest
from native_receipt_v2 import HEADER,ARM,QUOTE,decode

class ReceiptV2(unittest.TestCase):
    def setUp(self):
        self.segment=b'TBQSEQ01'+b''.join(QUOTE.pack(*q) for q in [(1,100,99,100),(2,200,101,102),(3,200,110,111),(4,300,120,121)])
        self.pins=[bytes([i])*32 for i in (1,2,3)]+[hashlib.sha256(self.segment).digest()]
        self.fields=[101,1,1,2,100,300]
        self.arms=[(1,2,200,2,102,0,101.,0.,100.),(1,2,200,3,103,0,110.,0.,1000.),(1,2,300,4,104,0,120.,0.,2000.),(1,2,200,3,103,0,110.,0.,1000.)]
    def run_decode(self):
        raw=HEADER.pack(b'TBMBREC2',*self.pins,*self.fields)+b''.join(ARM.pack(*x) for x in self.arms)
        return decode(raw,self.segment,*(x.hex() for x in self.pins),*self.fields,1)
    def alter(self,field,value):
        x=list(self.arms[1]);x[field]=value;self.arms[1]=tuple(x)
    def test_equal_timestamp(self):
        r=self.run_decode();self.assertEqual(r['result'][0]['exit_sequence'],102);self.assertEqual(r['result'][1]['exit_sequence'],103);self.assertFalse(r['training_qualified'])
    def test_wrong_exit_ordinal(self):
        self.alter(3,2);self.alter(4,102)
        with self.assertRaises(ValueError):self.run_decode()
    def test_wrong_parent(self):
        self.alter(4,104)
        with self.assertRaises(ValueError):self.run_decode()
    def test_wrong_time(self):
        self.alter(2,201)
        with self.assertRaises(ValueError):self.run_decode()
    def test_wrong_net(self):
        self.alter(8,999.)
        with self.assertRaises(ValueError):self.run_decode()
    def test_changed_segment(self):
        self.segment+=b'x'
        with self.assertRaises(ValueError):self.run_decode()
    def test_missing_arm(self):
        self.arms.pop()
        with self.assertRaises(ValueError):self.run_decode()

if __name__=='__main__':unittest.main()
