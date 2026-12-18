"""Offline Binance TradFi corpus staging; compatible with native parity drivers.

No network, admission, or trading authority. All reviewed archive windows are
UTC full days/months; only complete scheduled minutes enter the native stream.
"""
import argparse
import calendar
import datetime as dt
import hashlib
import json
import math
import os
from pathlib import Path
import struct
import tempfile
from bisect import bisect_right
from binance_offline_qualification import archive_rows
from external_research_feeds import METALS, need, integer

MINUTE=60000
DAY=1440
ROW=struct.Struct('<QQdd')


def canonical(x):
    return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()


def pin(x):
    return hashlib.sha256(canonical(x)).hexdigest()


def file_pin(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def checked(root,ref):
    need(type(ref) is dict and set(ref)=={'path','sha256'},'artifact reference')
    rel=Path(ref['path']);p=root/rel
    need(not rel.is_absolute() and '..' not in rel.parts and p.resolve().is_relative_to(root)
         and p.is_file() and not p.is_symlink() and file_pin(p)==ref['sha256'],'artifact path or pin')
    return p


def window(path,symbol):
    prefix=symbol+'-bookTicker-';name=path.name
    need(name.startswith(prefix) and name.endswith('.zip'),'archive name')
    s=name[len(prefix):-4]
    need(len(s) in (7,10),'archive date')
    d=dt.date.fromisoformat(s if len(s)==10 else s+'-01')
    need(s==d.isoformat()[:len(s)],'canonical date')
    days=1 if len(s)==10 else calendar.monthrange(d.year,d.month)[1]
    a=(d-dt.date(1970,1,1)).days*DAY
    return a*MINUTE,(a+days*DAY)*MINUTE


def build(plan_path,output):
    plan_path=Path(plan_path).resolve();root=plan_path.parent;output=Path(output)
    raw=plan_path.read_bytes();p=json.loads(raw)
    need(p['schema']=='TBBINANCECORPUSPLAN01' and p['symbol'] in METALS and
         p['venue']=='binance' and p['feed']=='um_tradfi' and p['settlement']=='USDT' and
         p['basis'] in ('bid','ask','midpoint') and all(integer(p[k]) for k in ('start','end','listed_ms','max_gap_ms')),
         'contract scope')
    start,end=p['start'],p['end'];symbol=p['symbol'];gap=p['max_gap_ms']
    need(start%DAY==end%DAY==0 and 120*DAY<=end-start<=366*DAY and
         p['listed_ms']<=start*MINUTE and end*MINUTE<2**64 and gap<=MINUTE,'corpus bounds')
    need(not output.exists() and output.parent.is_dir(),'exclusive output')
    calpath=checked(root,p['calendar']);calraw=calpath.read_bytes();cal=json.loads(calraw)
    need(set(cal)=={'identity','start','end','sessions'} and integer(cal['identity']) and
         cal['start']==start and cal['end']==end and type(cal['sessions']) is list and cal['sessions'],'calendar scope')
    last=start;sessions=[]
    for a,b in cal['sessions']:
        need(integer(a) and integer(b) and last<=a<b<=end and (not sessions or last<a),'calendar chronology')
        sessions.append((a*MINUTE,b*MINUTE));last=b
    starts=[a for a,_ in sessions]
    expected_minutes=sum((b-a)//MINUTE for a,b in sessions)
    expected_hours={h for a,b in cal['sessions'] for h in range(((a+59)//60)*60,b-59,60)}
    for k in ('contract_evidence','calendar_evidence','origin_evidence','cost_evidence'):
        need(checked(root,p[k]).stat().st_size>0,'empty review evidence')
    need(type(p['archives']) is list and 0<len(p['archives'])<=366,'archive roster')
    receipts=[];count=observed=largest=0;prev_min=-1;prev_session=-1;prev_ms=prev_id=prev_end=0;hours=set()
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        tmp=Path(tmp);stream=tmp/'quotes.tbq';side=tmp/'quotes.evidence.jsonl'
        with stream.open('xb') as f,side.open('xb') as ev:
            f.write(b'TBQSEQ01')
            for ref in p['archives']:
                path=checked(root,ref);a,b=window(path,symbol)
                need(start*MINUTE<=a<b<=end*MINUTE and prev_end<=a,'archive window overlap or bounds')
                first=count+1
                for q in archive_rows(path,ref['sha256'],symbol,a,b):
                    t=q['event_ms'];i=bisect_right(starts,t)-1
                    need(i>=0 and t<sessions[i][1] and prev_ms<=t and prev_id<q['update_id'],'session or cross-archive chronology')
                    if i!=prev_session:
                        if prev_session>=0:largest=max(largest,sessions[prev_session][1]-prev_ms)
                        for j in range(prev_session+1,i):largest=max(largest,sessions[j][1]-sessions[j][0])
                        largest=max(largest,t-sessions[i][0])
                    else:largest=max(largest,t-prev_ms)
                    minute=t//MINUTE
                    if minute!=prev_min:observed+=1
                    hours.add(minute//60*60)
                    prev_min,prev_session,prev_ms,prev_id=minute,i,t,q['update_id']
                    bid,ask=float(q['bid']),float(q['ask'])
                    need(math.isfinite(bid) and math.isfinite(ask) and 0<bid<=ask and
                         (q['bid']==q['ask'] or bid<ask),'binary64 price collapse')
                    count+=1;f.write(ROW.pack(count,t,bid,ask))
                    ev.write(canonical(dict(sequence=count,archive_sha256=ref['sha256'],update_id=prev_id,
                         transaction_ms=q['transaction_ms'],event_ms=t,bid=str(q['bid']),ask=str(q['ask']),
                         bid_qty=str(q['bid_qty']),ask_qty=str(q['ask_qty'])))+b'\n')
                need(count>=first,'empty archive')
                receipts.append(dict(sha256=ref['sha256'],start_ms=a,end_ms=b,first_sequence=first,last_sequence=count))
                prev_end=b
        need(count>0,'empty corpus')
        largest=max(largest,sessions[prev_session][1]-prev_ms)
        for a,b in sessions[prev_session+1:]:largest=max(largest,b-a)
        missing=expected_minutes-observed
        coverage=dict(calendar_id=cal['identity'],quotes=count,expected_open_minutes=expected_minutes,
                      observed_open_minutes=observed,missing_open_minutes=missing,
                      scheduled_closed_minutes=end-start-expected_minutes,max_open_gap_ms=largest,
                      structural_ready=missing==0 and largest<=gap,execution_qualified=False)
        paired=len(hours&expected_hours) if coverage['structural_ready'] else 0
        blockers=[]
        if not coverage['structural_ready']:blockers.append('OPEN_COVERAGE_HOLD')
        if paired<101 or paired!=len(expected_hours):blockers.append('PAIRED_H1_HOLD')
        status='HOLD' if blockers else 'STRUCTURAL_PASS'
        corpus=dict(schema='TBPROVIDERCORPUS01',provider='binance',lineage='binance_um_tradfi',symbol=symbol,
                    price_basis=p['basis'],start=start,end=end,max_gap_ms=gap,calendar_sha256=pin(cal),
                    calendar_evidence_sha256=p['calendar_evidence']['sha256'],profile_sha256=p['contract_evidence']['sha256'],
                    stream=dict(schema='TBQSEQ01',provider='binance',source='binance_um_tradfi',symbol=symbol,count=count,
                                stream_sha256=file_pin(stream),archives=receipts,execution_qualified=False),
                    quote_evidence_sha256=file_pin(side),coverage=coverage,status=status,blockers=blockers,
                    source_authenticated=False,execution_qualified=False)
        h1=dict(schema='TBH1PAIRED01',provider='binance',symbol=symbol,start=start,end=end,calendar_id=cal['identity'],
                expected_h1=len(expected_hours),paired_h1=paired,missing_h1=len(expected_hours)-paired)
        result=dict(schema='TBPROVIDEROFFLINE01',plan_sha256=hashlib.sha256(raw).hexdigest(),corpus=corpus,h1=h1,blockers=blockers,
                    status='HOLD' if blockers else 'DIAGNOSTIC_STREAM_PASS_PROVENANCE_HOLD',
                    source_authenticated=False,training_qualified=False,execution_qualified=False,economic_qualified=False,production_qualified=False)
        need(plan_path.read_bytes()==raw and checked(root,p['calendar']).read_bytes()==calraw,'inputs changed')
        output.mkdir()
        if not blockers:
            os.link(stream,output/'quotes.tbq');os.link(side,output/'quotes.evidence.jsonl')
        marker=tmp/'report.json';marker.write_bytes(canonical(result)+b'\n');os.link(marker,output/'report.json')
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--plan',required=True,type=Path);p.add_argument('--output',required=True,type=Path)
    a=p.parse_args();r=build(a.plan,a.output);print(r['status']);return 2 if r['blockers'] else 0


if __name__=='__main__':raise SystemExit(main())
