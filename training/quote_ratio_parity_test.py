"""End-to-end synthetic quote -> Python/C11 M1 -> native mathematical wire parity.

The reference path independently aggregates the same ticks in Python, then
runs the same native ratio engine. Not independent validation of its formulas.
"""
import struct
import subprocess
import sys
from calendar_corpus import Calendar, decode, WIRE_BYTES
from anonymous_coverage import completed_m1
from anonymous_stream import MAGIC, RECORD
from io import BytesIO

SESSIONS=((24000,31200),(34080,41280),(44160,44404))
PROBES=(31200,41280,44400,44401,44403,44404)
BAR=struct.Struct('<Qdddd')
HEADER=struct.Struct('<QB')

def fixture():
    rows=[]
    for a,b in SESSIONS:
        for t in range(a,b):
            if t==44401:continue  # actual missing open minute
            for j,offset in enumerate((5,5,17000,59999)):
                p=100+(t%401)*.0001+(j-2)*.001
                spread=(1+(t+j)%5)*.0002
                rows.append(RECORD.pack(len(rows)+1,t*60000+offset,p,p+spread))
    return MAGIC+b''.join(rows)

def parse(raw):
    out=[]
    i=0
    for expected in PROBES:
        t,ready=HEADER.unpack_from(raw,i);i+=HEADER.size
        assert t==expected and ready in (0,1)
        p=None
        if ready:
            p=decode(raw[i:i+WIRE_BYTES]);i+=WIRE_BYTES
            assert p.origin==t
        out.append(p)
    assert i==len(raw)
    return out

def main(executable):
    raw=fixture()
    cal=Calendar(17,24000,44404,SESSIONS)
    for basis,name in enumerate(('bid','ask','midpoint')):
        bars=b''.join(BAR.pack(b.end,b.o,b.h,b.l,b.c) for b in
                      completed_m1(BytesIO(raw),cal,cal.start,cal.end,name))
        direct=subprocess.run([executable,'bars'],input=bars,stdout=subprocess.PIPE,check=True).stdout
        native=subprocess.run([executable,str(basis)],input=raw,stdout=subprocess.PIPE,check=True).stdout
        assert direct==native,f'ratio wire mismatch: {name}'
        packets=parse(native)
        assert [p is not None for p in packets]==[False,True,False,True,False,False]
        p=packets[1]
        assert p.calendar[0]==17 and p.calendar[1]==24000 and p.calendar[4]==0
        assert p.calendar[5]==34081 and p.calendar[6]==2880 and p.calendar[13]==60
        p=packets[3]
        assert p.calendar[2]==241 and p.calendar[19]==3120
    print('Exact TBRATIO2 quote-to-observer parity: all three price bases, closure and missing-minute probes')

if __name__=='__main__':main(sys.argv[1])
