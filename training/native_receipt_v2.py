"""Read versioned ordinal-bearing replay receipts; diagnostic, never admission."""
import hashlib
import math
import struct

HEADER=struct.Struct('<8s32s32s32s32s6Q')
ARM=struct.Struct('<6Q3d')
QUOTE=struct.Struct('<QQdd')


def need(ok,msg):
    if not ok:raise ValueError(msg)


def decode(raw, segment, candidate_pin, manifest_pin, config_pin, segment_pin,
           parent_entry, local_entry, source, instrument, opened, deadline, direction):
    need(len(raw)==HEADER.size+4*ARM.size and direction in (-1,1),'receipt size or direction')
    magic,cp,mp,kp,sp,*fields=HEADER.unpack_from(raw)
    need(magic==b'TBMBREC2' and (cp.hex(),mp.hex(),kp.hex(),sp.hex())==
         (candidate_pin,manifest_pin,config_pin,segment_pin) and all(any(x) for x in (cp,mp,kp,sp)) and
         hashlib.sha256(segment).digest()==sp,'receipt pins')
    need(fields==[parent_entry,local_entry,source,instrument,opened,deadline] and
         0<local_entry<=parent_entry and source>0 and instrument>0 and 0<opened<deadline,'receipt scope')
    need(segment[:8]==b'TBQSEQ01' and (len(segment)-8)%QUOTE.size==0,'segment layout')
    count=(len(segment)-8)//QUOTE.size
    offset=parent_entry-local_entry
    need(local_entry<count and offset+count<2**64,'entry or ordinal bounds')
    arms=[];wanted={local_entry}
    for i in range(4):
        status,reason,close,local,parent,updates,fill,cost,net=ARM.unpack_from(raw,HEADER.size+i*ARM.size)
        need(status==1 and 1<=reason<=6 and opened<=close<=deadline and
             local_entry<local<=count and parent==offset+local and
             math.isfinite(fill) and fill>0 and math.isfinite(cost) and cost>=0 and math.isfinite(net),'arm scope')
        wanted.add(local)
        arms.append(dict(status=status,reason=reason,close_ms=close,local_exit_sequence=local,
                         exit_sequence=parent,accepted_updates=updates,fill=fill,cost_per_unit=cost,net_bps=net))
    quotes={};last=0
    for i,(seq,t,b,a) in enumerate(QUOTE.iter_unpack(memoryview(segment)[8:]),1):
        need(seq==i and t>0 and t>=last and math.isfinite(b) and math.isfinite(a) and 0<b<=a,'quote chronology')
        if i in wanted:quotes[i]=(t,b,a)
        last=t
    need(quotes[local_entry][0]==opened,'entry timestamp')
    entry=quotes[local_entry][2 if direction==1 else 1]
    for arm in arms:
        t,b,a=quotes[arm['local_exit_sequence']]
        need(t==arm['close_ms'] and direction*((b if direction==1 else a)-arm['fill'])>=0,'exit anchor')
        net=10000*((direction*(arm['fill']-entry)-arm['cost_per_unit'])/entry)
        need(math.isclose(net,arm['net_bps'],rel_tol=1e-12,abs_tol=1e-8),'legacy replay economics')
    return dict(schema='TBMBREC2_DIAGNOSTIC',native_receipt_sha256=hashlib.sha256(raw).hexdigest(),
                candidate_sha256=candidate_pin,manifest_sha256=manifest_pin,replay_config_sha256=config_pin,
                segment_sha256=segment_pin,entry_sequence=parent_entry,result=arms,
                funding_adjusted=False,training_qualified=False,execution_qualified=False,production_qualified=False)
