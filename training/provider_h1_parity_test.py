import sys, tempfile, struct, json, io, subprocess, pathlib, random
from provider_h1_parity import reference,run,sha,PAIR
P=pathlib.Path; exe=P(sys.argv[1]).resolve(); start=28000080; end=start+120*1440; gap=60000
sessions=[(start+i*1440,start+i*1440+60) for i in range(120)]
def raw_for(sessions,skip=None,edge=None,dense=False):
    rng=random.Random(3); rows=[]
    for a,b in sessions:
        for m in range(a,b):
            if m==skip:continue
            for offset in ((30001,30001,59999) if m==edge else (0,30000,59999) if dense else (0,0,59999)):
                p=100+rng.random();rows.append((len(rows)+1,m*60000+offset,p,p+.01))
    return b'TBQSEQ01'+b''.join(struct.pack('<QQdd',*r) for r in rows)
with tempfile.TemporaryDirectory() as d:
    d=P(d); schedule=d/'schedule'; stream=d/'quotes'; report=d/'report'; calpath=d/'cal'; out=d/'out'
    def compare(ss,raw,maxgap=gap):
        schedule.write_bytes(struct.pack('<QQQQ',start,end,len(ss),maxgap)+b''.join(struct.pack('<QQ',*x) for x in ss))
        q,e,p=reference(io.BytesIO(raw),start,end,ss,maxgap)
        n=subprocess.run([exe,schedule],input=raw,capture_output=True,check=True).stdout
        assert n==struct.pack('<Q',e)+b''.join(p)
        return q,e,len(p)
    raw=raw_for(sessions); assert compare(sessions,raw)==(21600,120,120)
    assert compare(sessions,raw_for(sessions,skip=start+10))==(21597,120,119)
    assert compare(sessions,raw_for(sessions,edge=start,dense=True),30000)==(21600,120,119)
    partial=[(start,start+30),(start+31,start+60)]+sessions[1:]; assert compare(partial,raw_for(partial))==(21597,119,119)
    adjacent=[(start,start+30),(start+30,start+60)]+sessions[1:]; assert compare(adjacent,raw_for(adjacent))==(21600,120,120)
    for bad in [raw[:-1],b'TBQSEQ01',b'BADMAGIC'+raw[8:],raw[:8]+struct.pack('<QQdd',1,start*60000,2.,1.)+raw[40:],raw[:8]+struct.pack('<QQdd',2,start*60000,1.,2.)+raw[40:]]:
        try:reference(io.BytesIO(bad),start,end,sessions,gap)
        except ValueError:pass
        else:raise AssertionError('Python accepted invalid input')
        assert subprocess.run([exe,schedule],input=bad,capture_output=True).returncode!=0
    cal=dict(identity=1,start=start,end=end,sessions=sessions); calpath.write_text(json.dumps(cal)); stream.write_bytes(raw)
    c=dict(schema='TBPROVIDERCORPUS01',status='STRUCTURAL_PASS',blockers=[],provider='dukascopy',symbol='EURUSD',start=start,end=end,max_gap_ms=gap,calendar_sha256=sha(json.dumps(cal,sort_keys=True,separators=(',',':')).encode()),stream=dict(count=21600,stream_sha256=sha(raw)))
    h=dict(schema='TBH1PAIRED01',provider='dukascopy',symbol='EURUSD',start=start,end=end,calendar_id=1,expected_h1=120,paired_h1=120,missing_h1=0)
    r=dict(schema='TBPROVIDEROFFLINE01',status='DIAGNOSTIC_STREAM_PASS_PROVENANCE_HOLD',blockers=[],training_qualified=False,corpus=c,h1=h);report.write_text(json.dumps(r))
    x=run(report,calpath,stream,exe,out);assert x['paired_h1']==120 and not x['training_qualified']
    try:run(report,calpath,stream,exe,out)
    except FileExistsError:pass
    else:raise AssertionError('overwrite')
    h['paired_h1']=119;report.write_text(json.dumps(r))
    try:run(report,calpath,stream,exe,d/'bad')
    except ValueError:pass
    else:raise AssertionError('bad H1 count')
    assert not (d/'bad').exists()
print('13 checks PASS: 5 parity cases, 5 malformed streams, full runner, overwrite, report mismatch')
