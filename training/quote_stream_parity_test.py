"""Synthetic Python/C11 binary and OHLC parity. No market qualification."""
import random
import struct
import subprocess
import sys

RECORD=struct.Struct('<QQdd')
BAR=struct.Struct('<Qdddd')

def fixture():
    rng=random.Random(169)
    rows=[]
    for a,b in ((100,160),(180,240)):
        for minute in range(a,b):
            if minute in (102,183,239):continue
            for offset in (0,0,1,123,59999):
                bid=rng.uniform(1,2400)
                ask=bid+rng.uniform(0,.15)
                rows.append((len(rows)+1,minute*60000+offset,bid,ask))
    return rows

def expected(rows,basis):
    groups={}
    for _,t,b,a in rows:
        p=(b,a,b+(a-b)*.5)[basis]
        groups.setdefault(t//60000+1,[]).append(p)
    return b''.join(BAR.pack(t,v[0],max(v),min(v),v[-1]) for t,v in groups.items())

def main(executable):
    rows=fixture()
    raw=b'TBQSEQ01'+b''.join(RECORD.pack(*r) for r in rows)
    for basis in range(3):
        run=subprocess.run([executable,str(basis)],input=raw,stdout=subprocess.PIPE,check=True)
        assert run.stdout==expected(rows,basis),f'OHLC parity mismatch: {basis}'
    for invalid in (raw[:-1],b'TBQSEQ01',b'BADMAGIC'+raw[8:]):
        run=subprocess.run([executable,'0'],input=invalid,stdout=subprocess.PIPE)
        assert run.returncode!=0,'malformed input accepted'
    print(f'Python/C11 exact binary OHLC parity: {len(rows)} quotes, {len(expected(rows,0))//BAR.size} bars per basis, all 3 bases')

if __name__=='__main__':main(sys.argv[1])
