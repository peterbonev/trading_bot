"""Offline single-writer append-only execution accounting; no broker commands."""
import decimal
import json
import os
from pathlib import Path
from decimal import Decimal, localcontext
from demo_position_reconciliation import need, pin, price, uint

GENESIS='0'*64
LIMIT=16384


def canonical(x):
    return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()


class Ledger:
    def __init__(self):
        self.seq=0;self.head=GENESIS;self.orders={};self.fills=set();self.last_event=None
    def apply(self,event):
        need(type(event) is dict and uint(event['seq']),'event sequence')
        if event['seq']==self.seq:
            need(canonical(self.last_event)==canonical(event),'conflicting duplicate');return False
        need(event['seq']==self.seq+1 and uint(event['order_id']),'sequence gap or order identity')
        oid=event['order_id'];kind=event['kind'];common={'seq','order_id','kind'}
        old=self.orders.get(oid);fill_id=None
        if kind=='INTENT':
            need(set(event)==common|{'quantity','symbol','side'} and old is None and
                 type(event['symbol']) is str and bool(event['symbol']) and event['side'] in ('LONG','SHORT'),'intent scope')
            new=dict(symbol=event['symbol'],side=event['side'],quantity=price(event['quantity']),filled=Decimal(0),notional=Decimal(0),ack='PENDING',cancelled=False)
        else:
            need(old is not None and not old['cancelled'] and old['ack']!='REJECTED','inactive order');new=old.copy()
            if kind in ('ACK_ACCEPT','ACK_REJECT','ACK_UNKNOWN'):
                need(set(event)==common and old['ack'] in ('PENDING','UNKNOWN') and
                     (kind!='ACK_UNKNOWN' or old['ack']=='PENDING') and
                     (kind!='ACK_REJECT' or old['filled']==0),'ack transition')
                new['ack']={'ACK_ACCEPT':'ACCEPTED','ACK_REJECT':'REJECTED','ACK_UNKNOWN':'UNKNOWN'}[kind]
            elif kind=='FILL':
                need(set(event)==common|{'fill_id','quantity','price'} and old['ack'] in ('ACCEPTED','UNKNOWN') and
                     uint(event['fill_id']) and event['fill_id'] not in self.fills,'fill identity or ack')
                fill_id=event['fill_id'];q,p=price(event['quantity']),price(event['price'])
                with localcontext() as ctx:
                    ctx.prec=160;ctx.traps[decimal.Inexact]=True
                    new['filled']+=q;new['notional']+=q*p
                need(new['filled']<=new['quantity'],'overfill')
            elif kind=='CANCEL_CONFIRMED':
                need(set(event)==common and old['ack']=='ACCEPTED' and old['filled']<old['quantity'],'cancel transition')
                new['cancelled']=True
            else:raise ValueError('unknown event')
        self.orders[oid]=new
        if fill_id is not None:self.fills.add(fill_id)
        self.seq=event['seq'];self.last_event=json.loads(canonical(event));return True
    def result(self):
        rows=[]
        for oid,o in sorted(self.orders.items()):
            pending=o['ack'] in ('PENDING','UNKNOWN')
            status=o['ack'] if pending or o['ack']=='REJECTED' else ('CANCELLED' if o['cancelled'] else 'FILLED' if o['filled']==o['quantity'] else 'PARTIAL' if o['filled'] else 'ACCEPTED')
            rows.append(dict(order_id=oid,status=status,symbol=o['symbol'],side=o['side'],quantity=str(o['quantity']),filled=str(o['filled']),notional=str(o['notional'])))
        return dict(schema='TBDEMOEXEC_REVIEW01',sequence=self.seq,head=self.head,orders=rows,
                    unresolved=[x['order_id'] for x in rows if x['status'] in ('PENDING','UNKNOWN','PARTIAL','ACCEPTED')],
                    source_authenticated=False,execution_qualified=False,order_authorized=False,production_qualified=False)


def replay(path, trusted_head):
    ledger=Ledger()
    with Path(path).open('rb') as f:
        while line:=f.readline(LIMIT+1):
            need(len(line)<=LIMIT and line.endswith(b'\n'),'torn or oversized record')
            row=json.loads(line);need(set(row)=={'prev','event','hash'} and row['prev']==ledger.head,'chain predecessor')
            body=dict(prev=row['prev'],event=row['event']);need(pin(body)==row['hash'],'chain hash')
            need(ledger.apply(row['event']),'duplicate in journal');ledger.head=row['hash']
    need(ledger.head==trusted_head,'external head mismatch');return ledger


def append(path, trusted_head, event):
    """Existing exclusive-owner journal. External head must be retained separately.
    A failure or crash after write requires independent recovery, never retry blindly.
    """
    ledger=replay(path,trusted_head)
    if not ledger.apply(event):return ledger.result()
    row=dict(prev=ledger.head,event=event);row['hash']=pin(row);raw=canonical(row)+b'\n'
    need(len(raw)<=LIMIT,'record size')
    with Path(path).open('ab',buffering=0) as f:
        need(f.write(raw)==len(raw),'short journal write');os.fsync(f.fileno())
    ledger.head=row['hash'];return ledger.result()
