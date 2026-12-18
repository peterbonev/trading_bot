"""Offline provider archive plan -> coverage-gated TBQSEQ01 diagnostic output.

All paths are operator-supplied. Never generates receipts or review evidence.
A completed report is required; a stream without its report is not admitted.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile

from anonymous_stream import records
from calendar_corpus import Calendar
from paired_h1 import tick_pairs, qualify as h1_qualify, MIN_H1
from provider_corpus import qualify, canonical, sha, need

RAW_LIMIT=128*1024*1024
META_LIMIT=16*1024*1024
PLAN_LIMIT=32*1024*1024


def read(path,limit):
    with path.open('rb') as f:
        data=f.read(limit+1)
    need(0<len(data)<=limit,'bounded input: '+str(path))
    return data


def run(plan_path,output):
    plan_path=Path(plan_path)
    output=Path(output)
    need(not output.exists() and output.parent.is_dir(),'new output directory required')
    p=json.loads(read(plan_path,PLAN_LIMIT))
    required={'provider','symbol','profile','profile_sha256','profile_evidence',
              'calendar','calendar_sha256','calendar_evidence','calendar_evidence_sha256',
              'start','end','max_gap_ms','basis','archives'}
    need(type(p) is dict and set(p)==required,'corpus plan schema')

    def load(name,limit=META_LIMIT):
        need(type(name) is str and name.strip(),'input path')
        return read(plan_path.parent/name,limit)

    profile=json.loads(load(p['profile']))
    c=json.loads(load(p['calendar']))
    need(type(c) is dict and set(c)=={'identity','start','end','sessions'}
         and type(c['sessions']) is list,'calendar schema')
    cal=Calendar(c['identity'],c['start'],c['end'],tuple(map(tuple,c['sessions'])))
    need(sha(load(p['profile_evidence']))==profile['evidence_sha256']
         and sha(load(p['calendar_evidence']))==p['calendar_evidence_sha256'],
         'decoder/calendar evidence mismatch')
    start,end=p['start'],p['end']
    need(type(start) is int and type(end) is int and start%60==end%60==0
         and 120*1440<=end-start<=366*1440,'120-366 day H1-aligned corpus window')
    need(type(p['archives']) is list and 0<len(p['archives'])<=200000,'archive list')
    base={'receipt','raw','receipt_sha256'}
    imported={'review','evidence'}

    def items():
        for item in p['archives']:
            need(type(item) is dict and set(item) in (base,base|imported),'archive entry')
            receipt=json.loads(load(item['receipt']))
            raw=load(item['raw'],RAW_LIMIT)
            x=(receipt,raw,item['receipt_sha256'])
            if imported<=item.keys():
                x+=(json.loads(load(item['review'])),load(item['evidence']))
            yield x

    with tempfile.TemporaryFile() as stage:
        report=qualify(items(),stage,provider=p['provider'],symbol=p['symbol'],
            profile=profile,profile_sha256=p['profile_sha256'],calendar=cal,
            calendar_sha256=p['calendar_sha256'],calendar_evidence_sha256=p['calendar_evidence_sha256'],
            start=start,end=end,max_gap_ms=p['max_gap_ms'],basis=p['basis'],min_calendar_days=120)
        h1=None
        blockers=list(report['blockers'])
        if report['status']=='STRUCTURAL_PASS':
            stage.seek(0)
            pairs=tick_pairs(((t,b,a) for _,t,b,a in records(stage)),cal,start,end,p['max_gap_ms'])
            h1=h1_qualify(pairs,cal,start,end,provider=p['provider'],symbol=p['symbol'],
                lineage=report['lineage'],raw_sha256=[x['sha256'] for x in report['stream']['archives']],
                mode='unknown' if p['provider']=='histdata' else 'tick-derived')
            # Unknown lineage is still useful for diagnostics, never venue deployment.
            blockers.extend(b for b in h1['blockers'] if b!='LINEAGE_OR_SAMPLING_HOLD')
            need(h1['minimum']==MIN_H1,'H1 policy')
        result=dict(schema='TBPROVIDEROFFLINE01',plan_sha256=sha(canonical(p)),
                    corpus=report,h1=h1,blockers=blockers,
                    status='HOLD' if blockers else 'DIAGNOSTIC_STREAM_PASS_PROVENANCE_HOLD',
                    source_authenticated=False,training_qualified=False,
                    execution_qualified=False,economic_qualified=False,production_qualified=False)
        # Exclusive output directory. Atomic file publication; report is the
        # completion marker. Interrupted runs require a new output directory.
        output.mkdir()
        if not blockers:
            stage.seek(0)
            with tempfile.NamedTemporaryFile(dir=output,delete=False) as out:
                temp=Path(out.name)
                h=hashlib.sha256()
                for block in iter(lambda:stage.read(1024*1024),b''):
                    h.update(block)
                    need(out.write(block)==len(block),'short stream write')
            try:
                need(h.hexdigest()==report['stream']['stream_sha256'],'published stream digest')
                os.link(temp,output/'quotes.tbq')
            finally:
                temp.unlink()
        with tempfile.NamedTemporaryFile(dir=output,delete=False) as out:
            temp=Path(out.name)
            out.write(canonical(result)+b'\n')
        try:os.link(temp,output/'report.json')
        finally:temp.unlink()
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--terms-reviewed',action='store_true')
    a=p.parse_args()
    need(a.terms_reviewed,'review provider terms and original source evidence')
    r=run(a.plan,a.output)
    print(json.dumps(dict(status=r['status'],blockers=r['blockers'],
                          paired_h1=None if r['h1'] is None else r['h1']['paired_h1']),indent=2))
    return 2 if r['status']=='HOLD' else 0


if __name__=='__main__':raise SystemExit(main())
