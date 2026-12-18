import math, struct, tempfile, subprocess, pathlib, sys
from ratio_formula_reference import Observer
P=pathlib.Path; start=28000080
BAR=struct.Struct('<Qdddd'); ROW=struct.Struct('<QQdd'); HEAD=struct.Struct('<QB'); N=18112

def compare(sessions,bars,raw,step,basis,executable):
    executable=str(P(executable).resolve())
    with tempfile.TemporaryDirectory() as d:
        d=P(d); schedule=d/'cal';schedule.write_bytes(struct.pack('<6Q',sessions[0][0],sessions[-1][1],11,len(sessions),step,50)+b''.join(struct.pack('<2Q',*s) for s in sessions))
        native=subprocess.run([executable,schedule,str(basis)],input=raw,stdout=subprocess.PIPE,check=True).stdout
        route=subprocess.run([executable,schedule,'bars'],input=b''.join(BAR.pack(*b) for b in bars),stdout=subprocess.PIPE,check=True).stdout
    assert native==route
    observer=Observer(sessions,11);pos=ready=probes=0;worst=0
    for b in bars:
        observer.push(b);t=b[0]
        if t%step:continue
        probes+=1;origin,flag=HEAD.unpack_from(native,pos);pos+=9;ref=observer.packet()
        assert origin==t and bool(flag)==(ref is not None),(t,flag,ref is not None)
        if not flag:continue
        ready+=1;tr=struct.unpack_from('<4Q',native,pos);pos+=32;assert tr==observer.trend(),(t,tr,observer.trend())
        pkt=native[pos:pos+N];pos+=N
        assert struct.unpack_from('<8s5Q',pkt)==(b'TBRATIO2',t,2,6,55,1902)
        masks=[];ratios=[]
        for i in range(6):
            v=struct.unpack_from('<Q55d',pkt,48+i*448);masks.append(v[0]);ratios.extend(v[1:])
        trail=struct.unpack_from('<1902d',pkt,2736);meta=struct.unpack_from('<7Qd12Q',pkt,17952)
        assert tuple(masks)==ref[0],(t,[i for i in range(6) if masks[i]!=ref[0][i]])
        for k,(a,c) in enumerate(zip(ratios,ref[1])):
            assert math.isclose(a,c,rel_tol=1e-8,abs_tol=1e-10),(t,'ratio',k,a,c)
            worst=max(worst,abs(a-c))
        for k,(a,c) in enumerate(zip(trail,ref[2])):
            assert math.isclose(a,c,rel_tol=1e-8,abs_tol=1e-10),(t,'trailing',k,a,c)
            worst=max(worst,abs(a-c))
        for k,(a,c) in enumerate(zip(meta,ref[3])):
            assert (math.isclose(a,c,rel_tol=1e-8,abs_tol=1e-10) if k==7 else a==c),(t,'metadata',k,a,c)
    assert pos==len(native) and ready>0
    return probes,ready,worst

def fixture(sessions,basis,skip=None,flat=False):
    raw=bytearray(b'TBQSEQ01'); bars=[];i=0
    for a,b in sessions:
        for t in range(a,b):
            if t==skip:continue
            v=[]
            for j,off in enumerate((0,30000)):
                p=1.2 if flat else 1.2+.001*math.sin(t*.037+j*.19)+.0001*math.cos(t*.017+j)
                ask=p+.0001;i+=1;raw+=ROW.pack(i,t*60000+off,p,ask)
                v.append((p,ask,p+(ask-p)*.5)[basis])
            bars.append((t+1,v[0],max(v),min(v),v[-1]))
    return bars,raw,i
def main(executable):
    ss=[(start,start+6000),(start+6240,start+15000)]
    for b in range(3):
        bars,raw,n=fixture(ss,b)
        print('H1 basis',b,n,len(bars),compare(ss,bars,raw,60,b,executable),flush=True)
    bars,raw,n=fixture(ss,0);print('H4 cadence',compare(ss,bars,raw,240,0,executable),flush=True)
    ss=[(start,start+14400)];bars,raw,n=fixture(ss,0,skip=start+13200)
    print('missing-open case',compare(ss,bars,raw,60,0,executable),flush=True)
    bars,raw,n=fixture(ss,0,flat=True);print('flat-price case',compare(ss,bars,raw,60,0,executable),flush=True)

if __name__=='__main__':main(sys.argv[1])
