"""Exact weighted-average position attribution, offline and diagnostic only."""
from fractions import Fraction
from review_evidence_store import pin,need
import re


def uint(x):return type(x) is int and 0<x<2**64


def amount(x):
    need(type(x) is str and len(x)<=64 and re.fullmatch(r'\d+(?:\.\d+)?',x) is not None,'decimal')
    v=Fraction(x);need(v>0,'nonpositive value');return v


def _attribute(rows,proof,status,pid,evidence):
    """Private pure kernel; inputs must originate in the verified mapping/session."""
    need(uint(pid) and type(evidence) is list,'position or evidence roster')
    intents={r['event']['order_id']:r['event'] for r in rows if r['event']['kind']=='INTENT'}
    selected=[r for r in rows if any(a['position_id']==pid for a in r['allocations'])]
    need(selected and len(selected)==len(evidence),'fill evidence coverage')
    q=basis=opened_qty=closed_qty=opened_value=closed_value=realized=Fraction(0)
    symbol=side=None;first=last=0;first_entry=last_exit=None;details=[]
    for r,ev in zip(selected,evidence):
        e,z=r['event'],r['source'];a=r['allocations'];seq=e['seq'];intent=intents[e['order_id']]
        need(type(ev) is dict and set(ev)=={'schema','scope_sha256','account_pin','capture_epoch','event_sequence','event_sha256',
             'allocations_sha256','capture_ordinal','native_order','native_fill','executed_ms'} and
             ev['schema']=='TBFILLIDENTITYREVIEW02' and pin(ev)==z['evidence_sha256'] and
             all(ev[k]==proof[k] for k in ('scope_sha256','account_pin','capture_epoch')) and
             ev['event_sequence']==seq and ev['event_sha256']==pin(e) and ev['allocations_sha256']==pin(a) and
             ev['capture_ordinal']==z['ordinal'] and ev['native_order']==z['native_order'] and ev['native_fill']==z['native_fill'] and
             uint(ev['executed_ms']) and ev['executed_ms']>=last and e['kind']=='FILL','fill evidence identity or chronology')
        t=ev['executed_ms'];last=t;px=amount(e['price']);parts=[x for x in a if x['position_id']==pid]
        need(all(x['fill_id']==e['fill_id'] for x in parts) and len({x['kind'] for x in parts})==1,'allocation identity/kind')
        kind=parts[0]['kind'];qty=sum((amount(x['quantity']) for x in parts),Fraction(0));need(qty<=amount(e['quantity']),'allocation quantity')
        if symbol is None:
            need(kind=='OPEN' and intent['side'] in ('LONG','SHORT'),'first allocation')
            symbol,side=intent['symbol'],intent['side'];first=t;first_entry=seq
        need(intent['symbol']==symbol and (q>0 or not details),'position reuse or symbol')
        delta=Fraction(0)
        if kind=='OPEN':
            need(intent['side']==side,'opening side');q+=qty;basis+=qty*px;opened_qty+=qty;opened_value+=qty*px
        elif kind=='CLOSE':
            need(intent['side']!=side and 0<qty<=q,'closing side/quantity')
            cost=basis*qty/q;delta=(1 if side=='LONG' else -1)*(qty*px-cost);realized+=delta
            q-=qty;basis-=cost;closed_qty+=qty;closed_value+=qty*px;last_exit=seq
        else:raise ValueError('allocation kind')
        details.append(dict(event_sequence=seq,capture_ordinal=z['ordinal'],native_fill=z['native_fill'],executed_ms=t,kind=kind,
                            quantity=str(qty),price=str(px),realized_gross=str(delta),remaining_quantity=str(q),remaining_basis=str(basis)))
    need(opened_qty==closed_qty+q and (q>0 or basis==0),'quantity conservation')
    current=status['positions'].get(pid)
    need((q==0 and current is None) or (q>0 and current==(symbol,side,q,basis)),'allocation cursor mismatch')
    return dict(schema='TBMULTIFILLATTRIBUTION01',position_id=pid,symbol=symbol,side=side,
                status='CLOSED' if q==0 else 'PARTIAL' if closed_qty else 'OPEN',opened_ms=first,last_fill_ms=last,
                first_entry_event_sequence=first_entry,last_exit_event_sequence=last_exit,
                opened_quantity=str(opened_qty),closed_quantity=str(closed_qty),remaining_quantity=str(q),remaining_basis=str(basis),
                weighted_open_price=str(opened_value/opened_qty),weighted_close_price=str(closed_value/closed_qty) if closed_qty else None,
                realized_gross=str(realized),fills=details,net_qualified=False,source_authenticated=False,
                execution_qualified=False,training_qualified=False,order_authorized=False,production_qualified=False)


def review(session,scope,mapping,evidence,request,trusted):
    from broker_execution_watermark import verify
    need(type(request) is dict and pin(request)==trusted and set(request)=={'schema','mapping_sha256','evidence_sha256',
         'position_id','execution_heads'} and request['schema']=='TBREPLAYEXECREVIEW02' and
         request['mapping_sha256']==pin(mapping) and request['evidence_sha256']==pin(evidence),'independent attribution review')
    proof=verify(session,scope,mapping,request['mapping_sha256']);status=session.status()
    need(request['execution_heads']==proof['heads'] and not status['unresolved'],'unresolved/stale execution')
    result=_attribute(mapping['rows'],proof,status,request['position_id'],evidence)
    need(session.status()==status and list(session.store.committed)==proof['heads'],'execution changed during review')
    return dict(result,review_sha256=trusted,execution_heads=proof['heads'],mapping_sha256=proof['mapping_sha256'])
