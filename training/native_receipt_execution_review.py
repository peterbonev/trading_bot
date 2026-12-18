"""Read-only comparison of V2 shadow replay and a reviewed, closed demo position."""
import hashlib
from fractions import Fraction
from demo_position_reconciliation import need,pin,price,uint
from broker_execution_watermark import verify
from native_receipt_v2 import decode,QUOTE


def sha(x):return hashlib.sha256(x).hexdigest()


def fill_evidence(row,proof,pid,evidence):
    z=row['source'];e=row['event']
    need(type(evidence) is dict and set(evidence)=={'schema','scope_sha256','account_pin','capture_epoch','position_id',
         'event_sequence','event_sha256','allocations_sha256','capture_ordinal','native_order','native_fill','executed_ms'} and
         evidence['schema']=='TBFILLIDENTITYREVIEW01' and pin(evidence)==z['evidence_sha256'] and
         all(evidence[k]==proof[k] for k in ('scope_sha256','account_pin','capture_epoch')) and
         evidence['position_id']==pid and evidence['event_sequence']==e['seq'] and evidence['event_sha256']==pin(e) and
         evidence['allocations_sha256']==pin(row['allocations']) and evidence['capture_ordinal']==z['ordinal'] and
         evidence['native_order']==z['native_order'] and evidence['native_fill']==z['native_fill'] and uint(evidence['executed_ms']),
         'fill identity evidence')
    return evidence['executed_ms']


def compare(session,scope,mapping,corpus,candidate,segment_review,config,executable,segment,raw,entry_evidence,exit_evidence,review,trusted):
    """Only a single complete OPEN and CLOSE is supported. Never writes a journal.

    The independently retained review pin binds the artifacts and their source
    relationship. Executable bytes are pinned, not proof they produced the receipt.
    Caller must authenticate source, executable run and all external evidence.
    """
    need(type(review) is dict and pin(review)==trusted and set(review)=={'schema','mapping_sha256','corpus_sha256',
         'candidate_sha256','segment_review_sha256','config_sha256','executable_sha256','segment_sha256','receipt_sha256',
         'entry_evidence_sha256','exit_evidence_sha256','position_id','entry_event_sequence','exit_event_sequence',
         'execution_heads','source_identity_reviewed'} and review['schema']=='TBREPLAYEXECREVIEW01' and
         review['source_identity_reviewed'] is True,'independent comparison review')
    for key,value in (('mapping',mapping),('corpus',corpus),('candidate',candidate),('segment_review',segment_review),
                      ('entry_evidence',entry_evidence),('exit_evidence',exit_evidence)):
        need(pin(value)==review[key+'_sha256'],'review pin: '+key)
    for key,value in (('config',config),('executable',executable),('segment',segment),('receipt',raw)):
        need(type(value) is bytes and bool(value) and sha(value)==review[key+'_sha256'],'artifact pin: '+key)
    proof=verify(session,scope,mapping,review['mapping_sha256']);st=session.status()
    pid=review['position_id'];en=review['entry_event_sequence'];ex=review['exit_event_sequence']
    need(uint(pid) and uint(en) and uint(ex) and en<ex<=proof['sequence'] and not st['unresolved'] and
         pid not in st['positions'] and review['execution_heads']==proof['heads'],'closed execution checkpoint')
    rows=mapping['rows'];found=[row for row in rows if any(a['position_id']==pid for a in row['allocations'])]
    need(len(found)==2 and [r['event']['seq'] for r in found]==[en,ex],'single open/close only')
    intents={r['event']['order_id']:r['event'] for r in rows if r['event']['kind']=='INTENT'}
    enter,leave=found;eo,xo=(intents[r['event']['order_id']] for r in found)
    need(eo['symbol']==xo['symbol']==corpus['symbol'] and eo['side']!=xo['side'],'position symbol or side')
    direction=1 if eo['side']=='LONG' else -1
    for row,kind in zip(found,('OPEN','CLOSE')):
        e=row['event'];a=row['allocations']
        need(e['kind']=='FILL' and len(a)==1 and a[0]['kind']==kind and a[0]['position_id']==pid and
             price(a[0]['quantity'])==price(e['quantity']),'full position fill required')
    qty=price(enter['event']['quantity']);need(qty==price(leave['event']['quantity']),'quantity mismatch')
    opened=fill_evidence(enter,proof,pid,entry_evidence);closed=fill_evidence(leave,proof,pid,exit_evidence)
    need(opened<=closed and opened==candidate['entry_ms'],'actual and replay entry time mismatch')
    c,m,s,p=candidate,corpus,segment_review,segment_review['plan'];start,end=p['start'],p['end'];local=p['entry_sequence']
    need(m['schema']=='TBMULTICORPUS01' and m['status']=='STRUCTURAL_PASS' and c['manifest_sha256']==review['corpus_sha256'] and
         c['replay_config_sha256']==review['config_sha256'] and c['segment_sha256']==review['segment_sha256'] and
         s['schema']=='TBQSEQ01' and s['execution_qualified'] is False and s['provider']==m['provider'] and
         s['source']==m['lineage'] and s['symbol']==m['symbol'] and s['calendar_id']==m['calendar_id'] and
         s['calendar_sha256']==m['calendar_sha256'] and s['parent_sha256']==m['stream_sha256'] and
         s['parent_count']==m['count'] and s['stream_sha256']==review['segment_sha256'] and
         all(uint(v) for v in (start,end,local,p['expected_rows'],p['source_id'],p['instrument_id'],s['parent_first_sequence'],
              s['parent_last_sequence'],s['parent_entry_sequence'],s['max_gap_ms'],c['entry_sequence'],c['deadline_ms'])) and
         p['source_id']==m['source_id'] and p['instrument_id']==m['instrument_id'] and
         p['basis']=={'bid':0,'ask':1,'midpoint':2}[m['basis']] and m['start']<=start<end<=m['end'] and
         start==c['origin']==opened//60000 and opened<c['deadline_ms']<=end*60000 and end<2**64//60000 and
         s['parent_first_sequence']+p['expected_rows']-1==s['parent_last_sequence']<=m['count'] and
         s['parent_first_sequence']+local-1==s['parent_entry_sequence']==c['entry_sequence'] and s['entry_ms']==opened,
         'reviewed segment scope')
    decoded=decode(raw,segment,review['candidate_sha256'],review['corpus_sha256'],review['config_sha256'],review['segment_sha256'],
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
    ep,xp=enter['event']['price'],leave['event']['price'];gross=direction*(Fraction(price(xp))-Fraction(price(ep)))
    need(session.status()==st and list(session.store.committed)==proof['heads'],'execution changed during review')
    return dict(schema='TBREPLAYEXEC_DIAGNOSTIC01',status='BOUND_COMPARISON_ONLY',review_sha256=trusted,
                execution_heads=proof['heads'],mapping_sha256=proof['mapping_sha256'],position_id=pid,
                actual=dict(symbol=eo['symbol'],side=eo['side'],quantity=str(qty),entry_price=ep,exit_price=xp,
                            entry_event_sequence=en,exit_event_sequence=ex,entry_capture_ordinal=entry_evidence['capture_ordinal'],
                            exit_capture_ordinal=exit_evidence['capture_ordinal'],opened_ms=opened,closed_ms=closed,
                            gross_per_unit=str(gross),late=closed>c['deadline_ms'],net_qualified=False),
                replay=dict(entry_price=entry,**decoded),source_authenticated=False,native_execution_authenticated=False,
                funding_adjusted=False,training_qualified=False,execution_qualified=False,order_authorized=False,production_qualified=False)
