"""Independent Decimal comparison of isolated native fill/funding economics."""
import ctypes as C
from decimal import Decimal as D
from pathlib import Path
import random
import subprocess
import tempfile
import unittest

U=C.c_uint64
F=C.c_double

class Quote(C.Structure):
    _fields_=[('ordinal',U),('ms',U),('bid',F),('ask',F),('bid_qty',F),('ask_qty',F)]
class Anchor(C.Structure):
    _fields_=[('ordinal',U),('ms',U),('price',F)]
class Funding(C.Structure):
    _fields_=[('ms',U),('rate',F),('mark',F)]
class Result(C.Structure):
    _fields_=[(x,F) for x in ('gross','fees','funding','net','net_bps')]


def reference(direction,qty,entry,exit,entry_fee,exit_fee,events,t0,t1):
    gross=direction*qty*(exit-entry)
    fees=qty*(entry*entry_fee+exit*exit_fee)
    funding=sum((-direction*qty*mark*rate for t,rate,mark in events if t0<t<t1),D(0))
    net=gross-fees+funding
    return gross,fees,funding,net,net*10000/(qty*entry)


class DecimalParity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();cls.addClassCleanup(cls.tmp.cleanup)
        root=Path(__file__).resolve().parents[1]/'experiments/a4_forecast'
        lib=Path(cls.tmp.name)/'libfill.so'
        subprocess.run(['cc','-std=c11','-O2','-Wall','-Wextra','-Wpedantic','-Werror','-ffp-contract=off','-shared','-fPIC',str(root/'native_fill_cost.c'),'-lm','-o',str(lib)],check=True)
        cls.lib=C.CDLL(str(lib));cls.fn=cls.lib.tb_native_fill_cost
        cls.fn.argtypes=[C.POINTER(Quote),C.c_size_t,Anchor,Anchor,C.c_int,F,F,F,U,U,C.POINTER(U),C.c_size_t,C.POINTER(Funding),C.c_size_t,C.POINTER(Result)]
        cls.fn.restype=C.c_int
    def test_four_arm_decimal(self):
        rng=random.Random(16912)
        for trial in range(100):
            direction=1 if trial%2==0 else -1
            qty=D(rng.randrange(1,100))/100
            bid=D(rng.randrange(10000,300000))/100
            prices=[bid+D(rng.randrange(-500,501))/100 for _ in range(5)]
            times=[100,200,200,300,400]
            spread=D('.03');fee1=D('.0002');fee2=D('.0005')
            events=[(150,D('.0001'),bid),(250,D('-.0002'),bid+D(1)),(350,D('.0003'),bid+D(2))]
            q=(Quote*5)(*(Quote(i,t,float(p),float(p+spread),100,100) for i,(t,p) in enumerate(zip(times,prices),1)))
            schedule=(U*3)(*(e[0] for e in events));fund=(Funding*3)(*(Funding(t,float(r),float(m)) for t,r,m in events))
            entry=prices[0]+(spread if direction==1 else 0)
            for i in range(1,5):
                exit=prices[i]+(spread if direction==-1 else 0)
                # Explicit adverse price stress, not an actual fill assumption.
                exit-=direction*D('.01')
                a=Anchor(1,times[0],float(entry));b=Anchor(i+1,times[i],float(exit));r=Result()
                self.assertEqual(self.fn(q,5,a,b,direction,float(qty),float(fee1),float(fee2),90,450,schedule,3,fund,3,C.byref(r)),1)
                expected=reference(direction,qty,entry,exit,fee1,fee2,events,times[0],times[i])
                for (field,_),value in zip(Result._fields_,expected):
                    actual=D(str(getattr(r,field)))
                    self.assertLessEqual(abs(actual-value),D('1e-8')+abs(value)*D('1e-12'),(trial,i,field))
    def test_same_time_ordinal(self):
        q=(Quote*3)(Quote(1,100,99,100,2,2),Quote(2,200,101,102,2,2),Quote(3,200,110,111,2,2))
        a=Anchor(1,100,100);r=Result()
        self.assertEqual(self.fn(q,3,a,Anchor(3,200,110),1,1,0,0,90,210,None,0,None,0,C.byref(r)),1)
        self.assertEqual(r.net,10)
        self.assertEqual(self.fn(q,3,a,Anchor(2,200,110),1,1,0,0,90,210,None,0,None,0,C.byref(r)),0)


if __name__=='__main__':unittest.main()
