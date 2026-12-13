"""Bind native TBMBREC1 settlements to the existing four-arm label adapter.

Offline only. The caller/reviewer still authenticates the native executable,
configuration, prewarmed observer, candidate generation and immutable input
files. A receipt is not a signature or proof of venue origin.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
from venue_training import pin, valid_hash

HEADER=struct.Struct('<8s32s32s32s32s6Q')
ARM=struct.Struct('<QQQd')
QUOTE=struct.Struct('<QQdd')
BASES={'bid':0,'ask':1,'midpoint':2}


def need(ok,message):
    if not ok:raise ValueError(message)


def uint(x):
    return type(x) is int and 0<x<2**64


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def read_json(path):
    return json.loads(Path(path).read_bytes())


def safe(root,name):
    need(type(name) is str and name and not Path(name).is_absolute() and
         '..' not in Path(name).parts,'relative evidence path')
    path=root/name
    need(path.resolve().is_relative_to(root) and path.is_file() and not path.is_symlink(),
         'evidence path')
    return path


def verify_segment(path,s,c,m):
    p=s['plan']
    need(s['schema']=='TBQSEQ01' and s['execution_qualified'] is False and
         s['provider']==m['provider'] and s['source']==m['lineage'] and
         s['symbol']==m['symbol'] and s['parent_sha256']==m['stream_sha256'] and
         s['parent_count']==m['count'] and s['calendar_id']==m['calendar_id'] and
         s['calendar_sha256']==m['calendar_sha256'] and
         s['stream_sha256']==c['segment_sha256'] and valid_hash(s['stream_sha256']) and
         all(uint(x) for x in (p['start'],p['end'],p['entry_sequence'],p['expected_rows'],
                               s['parent_first_sequence'],s['parent_last_sequence'],
                               s['parent_entry_sequence'],s['max_gap_ms'])) and
         p['source_id']==m['source_id'] and p['instrument_id']==m['instrument_id'] and
         p['basis']==BASES[m['basis']] and p['start']==c['origin'] and
         m['start']<=p['start']<p['end']<=m['end'] and
         c['deadline_ms']<=p['end']*60000 and p['entry_sequence']<p['expected_rows'] and
         s['parent_first_sequence']+p['expected_rows']-1==s['parent_last_sequence']<=m['count'] and
         s['parent_first_sequence']+p['entry_sequence']-1==s['parent_entry_sequence']==c['entry_sequence'] and
         s['entry_ms']==c['entry_ms'],'segment identity')
    h=hashlib.sha256()
    last=p['start']*60000
    with path.open('rb') as f:
        raw=f.read(8);h.update(raw);need(raw==b'TBQSEQ01','segment magic')
        for seq in range(1,p['expected_rows']+1):
            raw=f.read(QUOTE.size);h.update(raw);need(len(raw)==QUOTE.size,'truncated segment')
            i,t,b,a=QUOTE.unpack(raw)
            need(i==seq and last<=t<p['end']*60000 and t-last<=s['max_gap_ms'] and
                 t//60000-last//60000<=1 and (seq>1 or t//60000==p['start']) and
                 math.isfinite(b) and math.isfinite(a) and 0<b<=a,'segment quote')
            if seq==p['entry_sequence']:
                need(t==s['entry_ms'] and b==s['entry_bid'] and a==s['entry_ask'],'segment entry anchor')
            last=t
        need(not f.read(1) and last//60000==p['end']-1 and
             p['end']*60000-last<=s['max_gap_ms'] and h.hexdigest()==s['stream_sha256'],
             'segment coverage/digest')
    return p


def decode(raw,c,m,p):
    need(len(raw)==HEADER.size+4*ARM.size,'native receipt size')
    magic,cp,mp,kp,sp,parent,local,source,instrument,opened,deadline=HEADER.unpack_from(raw)
    need(magic==b'TBMBREC1' and cp.hex()==pin(c) and mp.hex()==pin(m) and
         kp.hex()==c['replay_config_sha256'] and sp.hex()==c['segment_sha256'] and
         parent==c['entry_sequence'] and local==p['entry_sequence'] and
         source==m['source_id'] and instrument==m['instrument_id'] and
         opened==c['entry_ms'] and deadline==c['deadline_ms'],'native receipt binding')
    arms=[]
    for i in range(4):
        status,reason,close,net=ARM.unpack_from(raw,HEADER.size+i*ARM.size)
        need(status==1 and 1<=reason<=6 and opened<=close<=deadline and
             math.isfinite(net) and not (net==0 and math.copysign(1,net)<0),
             'incomplete or noncanonical native arm')
        arms.append(dict(status=status,reason=reason,close_ms=close,net_bps=net))
    return dict(candidate_sha256=cp.hex(),manifest_sha256=mp.hex(),entry_sequence=parent,
                replay_config_sha256=kp.hex(),segment_sha256=sp.hex(),
                native_receipt_sha256=sha(raw),complete=True,evidence_complete=True,result=arms)


def assemble(manifest,roster,config,index_path,output):
    m=read_json(manifest);candidates=read_json(roster);k=sha(Path(config).read_bytes())
    index_path=Path(index_path).resolve();root=index_path.parent;index=read_json(index_path)
    need(m['schema']=='TBMULTICORPUS01' and m['status']=='STRUCTURAL_PASS' and
         type(candidates) is list and candidates and type(index) is list,'input roster')
    by={}
    for c in candidates:
        cp=pin(c)
        need(cp not in by and c['manifest_sha256']==pin(m) and
             c['replay_config_sha256']==k and uint(c['entry_sequence']) and
             uint(c['entry_ms']) and uint(c['deadline_ms']) and
             c['entry_ms']<c['deadline_ms'] and c['origin']==c['entry_ms']//60000,
             'candidate scope')
        by[cp]=c
    need(len({c['entry_sequence'] for c in candidates})==len(candidates) and
         len({c['origin'] for c in candidates})==len(candidates),'duplicate candidate')
    results={}
    for row in index:
        need(type(row) is dict and set(row)=={'candidate_sha256','segment_receipt','segment','native_receipt'},
             'receipt index')
        cp=row['candidate_sha256']
        need(cp in by and cp not in results,'unexpected or duplicate receipt')
        c=by[cp];s=read_json(safe(root,row['segment_receipt']))
        p=verify_segment(safe(root,row['segment']),s,c,m)
        results[cp]=decode(safe(root,row['native_receipt']).read_bytes(),c,m,p)
    need(set(results)==set(by),'missing native receipt')
    rows=[results[pin(c)] for c in candidates]
    with Path(output).open('x') as f:
        json.dump(rows,f,sort_keys=True,separators=(',',':'),allow_nan=False)
    return rows


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('manifest','roster','config','index','output'):
        p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args()
    assemble(a.manifest,a.roster,a.config,a.index,a.output)
    return 2


if __name__=='__main__':raise SystemExit(main())
