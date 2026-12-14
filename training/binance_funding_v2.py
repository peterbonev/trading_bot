"""Offline parent evidence -> ordinal V2 receipt -> native four-arm costs.
Externally pinned artifacts, no real fill, label, or admission authority.
"""
import ctypes as C
import hashlib
import json
import math
import re
from decimal import Decimal as D, localcontext
from pathlib import Path
from native_receipt_v2 import decode, QUOTE, need

U=C.c_uint64
F=C.c_double
ARMS=('fixed','pc_only','mbv_only','combined')
METALS={'XAUUSDT','XAGUSDT','XPTUSDT','XPDUSDT','COPPERUSDT'}
class Quote(C.Structure):
    _fields_=[('ordinal',U),('ms',U),('bid',F),('ask',F),('bid_qty',F),('ask_qty',F)]
class Anchor(C.Structure):
    _fields_=[('ordinal',U),('ms',U),('price',F)]
class Funding(C.Structure):
    _fields_=[('ms',U),('rate',F),('mark',F)]
class Arm(C.Structure):
    _fields_=[('exit',Anchor),('updates',U),('legacy_unit_cost',F)]
class Result(C.Structure):
    _fields_=[(x,F) for x in ('gross','commission','amendment','funding','net','net_bps')]


def sha(raw):return hashlib.sha256(raw).hexdigest()
def pin(obj):return sha(json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode())
def uint(x):return type(x) is int and 0<x<2**64
def decimal(x,positive=False):
    need(type(x) is str and len(x)<=64 and re.fullmatch(r'-?\d+(?:\.\d+)?',x) is not None,'decimal')
    d=D(x);need(math.isfinite(float(d)) and (not positive or d>0 and float(d)>0),'decimal bounds');return d


def reconcile(parent, sidecar, segment, raw, report_raw, candidate, policy, funding,
              library, trusted, *, parent_index=None, max_segment_rows=1000000):
    """trusted is an independently retained exact artifact-pin mapping, not a
    self-generated approval. Inputs are immutable bytes; library local only.
    Caller must independently review source, config, candidate and native build.
    """
    library=Path(library).resolve();libpin=sha(library.read_bytes())
    need(parent_index is None or (parent is None and sidecar is None),'choose one parent source')
    pins=dict(parent=sha(parent) if parent_index is None else parent_index.parent_sha,
              sidecar=sha(sidecar) if parent_index is None else parent_index.sidecar_sha,segment=sha(segment),receipt=sha(raw),
              report=sha(report_raw),candidate=pin(candidate),policy=pin(policy),funding=pin(funding),library=libpin)
    need(pins==trusted,'trusted artifact roster')
    report=json.loads(report_raw);corpus=report['corpus'];stream=corpus['stream'];symbol=corpus['symbol']
    need(report['status']=='DIAGNOSTIC_STREAM_PASS_PROVENANCE_HOLD' and not report['blockers'] and
         corpus['provider']=='binance' and corpus['lineage']=='binance_um_tradfi' and symbol in METALS and
         stream['stream_sha256']==pins['parent'] and corpus['quote_evidence_sha256']==pins['sidecar'] and
         candidate['stream_sha256']==pins['parent'] and candidate['segment_sha256']==pins['segment'] and
         candidate['cost_policy_sha256']==pins['policy'] and policy['report_sha256']==pins['report'] and
         policy['funding_sha256']==pins['funding'] and policy['symbol']==symbol and
         policy['funding_coverage_reviewed'] is True and policy['fee_schedule_reviewed'] is True,'scope')
    d={'LONG':1,'SHORT':-1}[candidate['side']];qty=decimal(candidate['quantity'],True)
    t0,end,seq,local=(candidate[k] for k in ('entry_ms','deadline_ms','entry_sequence','local_entry_sequence'))
    need(all(uint(x) for x in (t0,end,seq,local,candidate['source_id'],candidate['instrument_id'])) and t0<end,'candidate')
    receipt=decode(raw,segment,pins['candidate'],candidate['manifest_sha256'],candidate['replay_config_sha256'],
                   pins['segment'],seq,local,candidate['source_id'],candidate['instrument_id'],t0,end,d)
    need(uint(max_segment_rows) and 0<(len(segment)-8)//QUOTE.size<=max_segment_rows,'segment budget')
    if parent_index is not None:
        need(parent_index.count==stream['count'],'parent count')
        quotes=[];prices=[]
        for j,t,b,a,p in parent_index.segment_rows(segment,seq-local,max_segment_rows):
            quotes.append(Quote(j,t,b,a,float(p[2]),float(p[3])));prices.append(p)
    else:
        need(parent[:8]==b'TBQSEQ01' and (len(parent)-8)%QUOTE.size==0,'parent layout')
        count=(len(parent)-8)//QUOTE.size;lines=sidecar.splitlines();offset=seq-local
        nseg=(len(segment)-8)//QUOTE.size
        need(count==stream['count']==len(lines) and offset+nseg<=count,'parent count')
        quotes=[];prices=[];last=update=0
        for i,(s,t,b,a) in enumerate(QUOTE.iter_unpack(memoryview(parent)[8:]),1):
            x=json.loads(lines[i-1]);bp,ap,bq,aq=[decimal(x[k],True) for k in ('bid','ask','bid_qty','ask_qty')]
            u=x['update_id'];tx=x['transaction_ms']
            need(s==i==x['sequence'] and uint(t) and t==x['event_ms'] and t>=last and uint(u) and u>update and
                 uint(tx) and tx<=t and bp<=ap and b==float(bp) and a==float(ap) and (bp==ap or b<a),'parent evidence')
            last,update=t,u
            if offset<i<=offset+nseg:
                j=i-offset;need(segment[8+(j-1)*32:8+j*32]==QUOTE.pack(j,t,b,a),'segment parent mismatch')
                quotes.append(Quote(j,t,b,a,float(bq),float(aq)));prices.append((bp,ap,bq,aq))
    start,stop=policy['funding_start_ms'],policy['funding_end_ms'];schedule=policy['expected_funding_ms']
    need(uint(start) and uint(stop) and start<=t0<end<=stop and all(uint(t) and start<=t<=stop for t in schedule) and
         schedule==sorted(set(schedule)) and [x['fundingTime'] for x in funding]==schedule and
         all(x['symbol']==symbol for x in funding),'funding roster')
    f=[(x['fundingTime'],decimal(x['fundingRate']),decimal(x['markPrice'],True)) for x in funding]
    ef,xf,legacy,amend=[decimal(policy[k]) for k in ('entry_fee','exit_fee','legacy_round_trip_bps','amendment_bps')]
    need(0<=ef<1 and 0<=xf<1 and 0<=legacy<10000 and 0<=amend<10000,'fees')
    ins,outs=(1,0) if d==1 else (0,1);p0=prices[local-1][ins]
    need(qty<=prices[local-1][ins+2],'entry liquidity')
    native_arms=[];expected=[]
    with localcontext() as ctx:
        ctx.prec=80
        for a in receipt['result']:
            j=a['local_exit_sequence'];p1=D(str(a['fill']));close=a['close_ms'];updates=a['accepted_updates']
            need(qty<=prices[j-1][outs+2] and t0 not in schedule and close not in schedule,'exit liquidity or funding tie')
            need(abs(D(str(a['cost_per_unit']))-p0*(legacy+updates*amend)/10000)<=D('1e-10')+abs(p0*(legacy+updates*amend)/10000)*D('1e-12'),'legacy fee mismatch')
            gross=d*qty*(p1-p0);commission=qty*(p0*ef+p1*xf);amendment=qty*p0*updates*amend/10000
            cash=sum((-d*qty*mark*rate for t,rate,mark in f if t0<t<close),D(0))
            net=gross-commission-amendment+cash
            expected.append((gross,commission,amendment,cash,net,net*10000/(qty*p0)))
            native_arms.append(Arm(Anchor(j,close,a['fill']),updates,a['cost_per_unit']))
    lib=C.CDLL(str(library));fn=lib.tb_funding_arms
    fn.argtypes=[C.POINTER(Quote),C.c_size_t,Anchor,C.POINTER(Arm),C.c_int,F,F,F,F,F,U,U,C.POINTER(U),C.c_size_t,C.POINTER(Funding),C.c_size_t,C.POINTER(Result)]
    fn.restype=C.c_int
    result=(Result*4)();q=(Quote*len(quotes))(*quotes);a=(Arm*4)(*native_arms)
    times=(U*len(f))(*schedule);fund=(Funding*len(f))(*(Funding(t,float(r),float(m)) for t,r,m in f))
    need(fn(q,len(q),Anchor(local,t0,float(p0)),a,d,float(qty),float(ef),float(xf),float(legacy),float(amend),start,stop,times,len(f),fund,len(f),result)==1,'native four-arm refusal')
    rows=[]
    for name,r,e,old in zip(ARMS,result,expected,receipt['result']):
        vals={k:getattr(r,k) for k,_ in Result._fields_}
        need(all(math.isfinite(v) and abs(D(str(v))-x)<=D('1e-8')+abs(x)*D('1e-12') for v,x in zip(vals.values(),e)),'Decimal/native mismatch')
        rows.append(dict(arm=name,exit_sequence=old['exit_sequence'],close_ms=old['close_ms'],legacy_net_bps=old['net_bps'],**vals))
    need(sha(library.read_bytes())==libpin,'library changed')
    return dict(schema='TBBINANCEFUNDINGV2_DIAGNOSTIC',pins=pins,result=rows,
                source_authenticated=False,execution_qualified=False,training_qualified=False,economic_qualified=False,production_qualified=False)
