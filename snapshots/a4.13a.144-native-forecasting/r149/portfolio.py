"""Strict observed portfolio reducer. Not an account reconciliation or order API."""
from dataclasses import dataclass
import re
I64=2**63-1
def integer(s,lo=0,hi=I64):
    if not re.fullmatch(r'-?(0|[1-9][0-9]{0,18})',s):raise ValueError('integer encoding')
    n=int(s)
    if not lo<=n<=hi:raise ValueError('integer bounds')
    return n
def pair(s):
    if not re.fullmatch(r'[A-Z]{3}/[A-Z]{3}',s):raise ValueError('symbol')
    return s
def ident(s):
    if not re.fullmatch(r'(?:[0-9a-f]{2}){1,64}',s):raise ValueError('identifier')
    return s
@dataclass(frozen=True)
class Account:
    currency:str
    equity:int
    margin:int
    leverage:int
    receipt:int
@dataclass(frozen=True)
class Exposure:
    amount:int
    price:int
    receipt:int
@dataclass(frozen=True)
class Order:
    order:str
    execution:str
    pair:str
    status:str
    side:str
    cumulative:int
    leaves:int
    average:int
    retry:str
    receipt:int
    @property
    def state(self):
        if self.status=='2' and self.cumulative>0 and self.average>0:return 'PARTIAL' if self.leaves else 'FILLED'
        if self.status=='A':return 'PENDING'
        if self.status=='B':return 'EXECUTING'
        if self.status=='4' and self.leaves==0:return 'CANCELED'
        if self.status=='8':return 'RETRY_UNKNOWN' if self.retry=='N' else 'REJECTED' if not self.leaves else 'UNKNOWN'
        return 'UNKNOWN'
class Portfolio:
    def __init__(self):
        self.account=None;self.exposures={};self.orders={};self.executions={};self.receipt=-1
    def apply(self,kind,f):
        t=integer(f[-1])
        if t<self.receipt:raise ValueError('trade receipt regression')
        if kind=='U2':
            c=f[0]
            if not re.fullmatch(r'[A-Z]{3}',c):raise ValueError('currency')
            self.account=Account(c,integer(f[1],-I64),integer(f[2],-I64),integer(f[3],1),t)
            out=self.account
        elif kind=='U3':
            p=pair(f[0]);a=integer(f[1],-I64);v=integer(f[2])
            if a and not v:raise ValueError('exposure price')
            if p not in self.exposures and len(self.exposures)>=10000:raise ValueError('capacity')
            out=Exposure(a,v,t);self.exposures[p]=out
        elif kind=='ER':
            o,e,p=ident(f[0]),ident(f[1]),pair(f[2])
            status,side=f[3:5];retry=f[8]
            if status not in ('A','B','2','4','8') or side not in ('1','2','7') or (side=='7' and status not in ('4','8')) or retry not in ('Y','N','-'):raise ValueError('order evidence')
            out=Order(o,e,p,status,side,integer(f[5]),integer(f[6]),integer(f[7]),retry,t)
            if out.state=='UNKNOWN' or (status=='2' and (not out.cumulative or not out.average)):raise ValueError('unknown order state')
            if e in self.executions:raise ValueError('duplicate accepted execution')
            old=self.orders.get(o)
            if old and (old.pair!=p or old.cumulative>out.cumulative or old.state in ('FILLED','CANCELED','REJECTED') or (old.side!=side and side!='7')):raise ValueError('order regression')
            if len(self.executions)>=10000:raise ValueError('capacity')
            self.executions[e]=out;self.orders[o]=out
        else:raise ValueError('kind')
        self.receipt=t;return out
