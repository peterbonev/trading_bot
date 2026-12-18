"""Bind independently reviewed replay evidence to multi-fill execution accounting.

A single replay entry is compared with the first actual entry timestamp only.
This does not assert equality of fills, position size, or net economics.
"""
import hashlib
from review_evidence_store import pin, need
from multifill_execution_attribution import review as attribute, uint
from native_receipt_v2 import decode, QUOTE


def sha(x):return hashlib.sha256(x).hexdigest()


def compare(session,scope,mapping,evidence,attribution_request,corpus,candidate,
            segment_review,config,executable,segment,raw,request,trusted):
    need(type(request) is dict and pin(request)==trusted and set(request)=={
         'schema','attribution_sha256','corpus_sha256','candidate_sha256','segment_review_sha256',
         'config_sha256','executable_sha256','segment_sha256','receipt_sha256','source_identity_reviewed'} and
         request['schema']=='TBMULTIFILLREPLAYREVIEW01' and request['source_identity_reviewed'] is True,
         'independent replay/attribution review')
    for key,value in (('attribution',attribution_request),('corpus',corpus),('candidate',candidate),('segment_review',segment_review)):
        need(pin(value)==request[key+'_sha256'],'review pin: '+key)
    for key,value in (('config',config),('executable',executable),('segment',segment),('receipt',raw)):
        need(type(value) is bytes and bool(value) and sha(value)==request[key+'_sha256'],'artifact pin: '+key)
    actual=attribute(session,scope,mapping,evidence,attribution_request,request['attribution_sha256'])
    c,m,s,p=candidate,corpus,segment_review,segment_review['plan'];start,end=p['start'],p['end'];local=p['entry_sequence']
    opened=actual['opened_ms'];direction=1 if actual['side']=='LONG' else -1
    need(m['schema']=='TBMULTICORPUS01' and m['status']=='STRUCTURAL_PASS' and m['symbol']==actual['symbol'] and
         c['manifest_sha256']==request['corpus_sha256'] and c['replay_config_sha256']==request['config_sha256'] and
         c['segment_sha256']==request['segment_sha256'] and s['schema']=='TBQSEQ01' and s['execution_qualified'] is False and
         s['provider']==m['provider'] and s['source']==m['lineage'] and s['symbol']==m['symbol'] and
         s['calendar_id']==m['calendar_id'] and s['calendar_sha256']==m['calendar_sha256'] and
         s['parent_sha256']==m['stream_sha256'] and s['parent_count']==m['count'] and s['stream_sha256']==request['segment_sha256'] and
         all(uint(v) for v in (start,end,local,p['expected_rows'],p['source_id'],p['instrument_id'],s['parent_first_sequence'],
              s['parent_last_sequence'],s['parent_entry_sequence'],s['max_gap_ms'],c['entry_sequence'],c['deadline_ms'])) and
         p['source_id']==m['source_id'] and p['instrument_id']==m['instrument_id'] and
         p['basis']=={'bid':0,'ask':1,'midpoint':2}[m['basis']] and m['start']<=start<end<=m['end'] and
         start==c['origin']==opened//60000 and c['entry_ms']==opened<c['deadline_ms']<=end*60000 and end<2**64//60000 and
         s['parent_first_sequence']+p['expected_rows']-1==s['parent_last_sequence']<=m['count'] and
         s['parent_first_sequence']+local-1==s['parent_entry_sequence']==c['entry_sequence'] and s['entry_ms']==opened,
         'reviewed segment scope')
    decoded=decode(raw,segment,request['candidate_sha256'],request['corpus_sha256'],request['config_sha256'],request['segment_sha256'],
                   c['entry_sequence'],local,m['source_id'],m['instrument_id'],opened,c['deadline_ms'],direction)
    need((len(segment)-8)//QUOTE.size==p['expected_rows'],'segment row count')
    last=start*60000;entry=None
    for i,t,b,a in QUOTE.iter_unpack(memoryview(segment)[8:]):
        need(last<=t<end*60000 and t-last<=s['max_gap_ms'] and t//60000-last//60000<=1 and
             (i!=1 or t//60000==start),'segment gap')
        if i==local:
            need(b==s['entry_bid'] and a==s['entry_ask'],'segment entry BBO');entry=a if direction==1 else b
        last=t
    need(last//60000==end-1 and end*60000-last<=s['max_gap_ms'],'segment tail coverage')
    # Receipt is an independent single-entry counterfactual, not a reconstruction
    # of the actual multi-fill execution. Never subtract unlike profit measures.
    st=session.status()
    need([st['head'],st['allocation_head']]==actual['execution_heads'] and list(session.store.committed)==actual['execution_heads'] and not st['unresolved'],'execution changed during review')
    return dict(schema='TBMULTIFILLREPLAYDIAGNOSTIC01',status='BOUND_COMPARISON_ONLY',review_sha256=trusted,
                actual=actual,replay=dict(entry_price=entry,**decoded),actual_complete=actual['status']=='CLOSED',
                comparable_net=False,source_authenticated=False,native_execution_authenticated=False,
                funding_adjusted=False,training_qualified=False,execution_qualified=False,order_authorized=False,production_qualified=False)
