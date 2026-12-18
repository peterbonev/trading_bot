"""Offline Binance BBO-size and funding reconciliation of four-arm settlements.

Not a fill simulator. The native receipt's timestamp must uniquely identify
each exit in the immutable quote stream. No proof of fills or latency.
"""
import json
import hashlib
from pathlib import Path
from decimal import Decimal
from binance_native_corpus import ROW,file_pin,canonical,pin
from binance_offline_qualification import settled_cost,decimal
from external_research_feeds import need,integer,METALS

ARMS=('fixed','pc_only','mbv_only','combined')

def reconcile(bundle,report_sha256,candidate,receipt,policy,funding):
    root=Path(bundle);report=root/'report.json';stream=root/'quotes.tbq';side=root/'quotes.evidence.jsonl'
    need(file_pin(report)==report_sha256,'report pin')
    r=json.loads(report.read_bytes());c=r['corpus'];s=c['stream'];symbol=c['symbol']
    need(r['status']=='DIAGNOSTIC_STREAM_PASS_PROVENANCE_HOLD' and not r['blockers'] and
         c['provider']=='binance' and symbol in METALS and file_pin(stream)==s['stream_sha256'] and
         file_pin(side)==c['quote_evidence_sha256'],'corpus scope')
    need(policy['symbol']==symbol and policy['report_sha256']==report_sha256 and
         policy['funding_sha256']==pin(funding) and policy['funding_coverage_reviewed'] is True and
         policy['fee_schedule_reviewed'] is True and
         candidate['cost_policy_sha256']==pin(policy) and candidate['stream_sha256']==s['stream_sha256'],
         'cost policy')
    need(receipt['candidate_sha256']==pin(candidate) and receipt['complete'] is True and
         receipt['evidence_complete'] is True and len(receipt['result'])==4 and
         receipt['entry_sequence']==candidate['entry_sequence'] and
         receipt['segment_sha256']==candidate['segment_sha256'] and
         receipt['manifest_sha256']==candidate['manifest_sha256'] and
         receipt['replay_config_sha256']==candidate['replay_config_sha256'],'receipt binding')
    qty=decimal(candidate['quantity'],True);direction=candidate['side']
    need(direction in ('LONG','SHORT'),'side')
    t0=candidate['entry_ms'];deadline=candidate['deadline_ms'];seq=candidate['entry_sequence']
    need(all(integer(x) for x in (t0,deadline,seq)) and t0<deadline,'entry bounds')
    times=[]
    for arm in receipt['result']:
        t=arm['close_ms'];need(arm['status']==1 and integer(t) and t0<t<=deadline,'unsettled arm')
        times.append(t)
    matches={t:[] for t in times};entry=None;count=0
    with stream.open('rb') as f,side.open('rb') as e:
        need(f.read(8)==b'TBQSEQ01','magic')
        while raw:=f.read(ROW.size):
            need(len(raw)==ROW.size,'native quote size')
            i,t,b,a=ROW.unpack(raw);x=json.loads(e.readline());count+=1
            need(i==count==x['sequence'] and t==x['event_ms'] and
                 b==float(decimal(x['bid'],True)) and a==float(decimal(x['ask'],True)) and b<=a,'quote evidence mismatch')
            if i==seq:entry=x
            if t in matches:
                need(len(matches[t])<1,'ambiguous exit timestamp')
                matches[t].append(x)
        need(not e.read(1) and count==s['count'],'stream length')
    need(entry is not None and entry['event_ms']==t0 and all(len(v)==1 for v in matches.values()),'entry/exit anchor')
    need(file_pin(stream)==s['stream_sha256'] and file_pin(side)==c['quote_evidence_sha256'] and
         file_pin(report)==report_sha256,'input changed')
    need(policy['funding_start_ms']<=t0<deadline<=policy['funding_end_ms'],'funding coverage bounds')
    schedule=policy['expected_funding_ms'];need(schedule==sorted(set(schedule)) and
         all(integer(t) and policy['funding_start_ms']<=t<=policy['funding_end_ms'] for t in schedule) and
         [x['fundingTime'] for x in funding]==schedule and all(x['symbol']==symbol for x in funding),'funding schedule mismatch')
    ins,outs=('ask','bid') if direction=='LONG' else ('bid','ask')
    need(qty<=decimal(entry[ins+'_qty'],True),'entry visible size insufficient')
    result=[]
    for name,t in zip(ARMS,times):
        exit=matches[t][0]
        need(qty<=decimal(exit[outs+'_qty'],True),'exit visible size insufficient')
        need(t0 not in schedule and t not in schedule,'funding/fill ordering ambiguous')
        selected=[x for x in funding if t0<x['fundingTime']<t]
        z=settled_cost(direction,candidate['quantity'],entry[ins],exit[outs],t0,t,
                       policy['entry_fee'],policy['exit_fee'],
                       [x for x in schedule if t0<x<t],selected,symbol)
        result.append(dict(arm=name,entry_sequence=seq,exit_sequence=exit['sequence'],close_ms=t,**z))
    return dict(schema='TBBINANCECOSTRECEIPT01',candidate_sha256=pin(candidate),native_result_sha256=pin(receipt),
                report_sha256=report_sha256,policy_sha256=pin(policy),result=result,
                status='BBO_COST_DIAGNOSTIC_ONLY',execution_qualified=False,training_qualified=False,
                economic_qualified=False,production_qualified=False)
