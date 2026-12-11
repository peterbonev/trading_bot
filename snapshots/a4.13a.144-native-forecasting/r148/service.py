"""Read-only local fixture process supervisor. No broker authentication or order channel."""
import os,subprocess,threading,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'r147'),str(ROOT/'r142')]
from orchestrator import Orchestrator,Quote, timestamp
class Consumer:
    def __init__(self):
        self.o=Orchestrator();self.active={};self.seen=set();self.high={};self.quotes=[];self.exposures={};self.trade_events=[];self.account_seen=False;self.ends=[];self.candles=0;self.held=False
    def push(self,line):
        if self.held:raise ValueError('held')
        try:
            if len(line)>481 or not line.endswith(b'\n'):raise ValueError('frame')
            fields=line.decode('ascii').strip().split(' ');kind=fields[0]
            if kind=='BEGIN' and len(fields)==3:
                c,e=fields[1],int(fields[2])
                if self.ends or c not in ('F','T') or c in self.seen or e<=0 or e in self.active.values():raise ValueError('begin')
                self.active[c]=e;self.seen.add(c);self.high[c]=0
            elif kind=='END' and len(fields)==4:
                c,e,reason=fields[1],int(fields[2]),fields[3]
                if self.active.get(c)!=e or reason not in ('CONTROLLED','TRANSPORT_LOST','PEER_TEARDOWN','HOLD'):raise ValueError('end')
                del self.active[c];self.ends.append((c,e,reason));self.exposures.clear();self.account_seen=False;self.o=Orchestrator()
            elif kind in ('W','U2','U3'):
                c='F' if kind=='W' else 'T'
                if len(fields)!={'W':7,'U2':3,'U3':5}[kind]:raise ValueError('arity')
                ep,seq=map(int,fields[1:3])
                if self.ends or self.active.get(c)!=ep or seq<=self.high[c]:raise ValueError('epoch/seq')
                self.high[c]=seq
                if kind=='W':
                    q=Quote(ep,seq,fields[3],timestamp(fields[4]),int(fields[5]),int(fields[6]))
                    if len(self.quotes)>=100000:raise ValueError('fixture observation cap')
                    r=self.o.push(q);self.candles+=len(r['candles']);self.quotes.append(q)
                elif kind=='U2':
                    if len(self.trade_events)>=100000:raise ValueError('trade observation cap')
                    self.account_seen=True;self.trade_events.append((ep,seq,kind,None,None))
                else:
                    import re
                    p=fields[3];a=int(fields[4])
                    if not re.fullmatch(r'[A-Z]{3}/[A-Z]{3}',p) or not -(2**63)<a<2**63:raise ValueError('exposure')
                    if len(self.trade_events)>=100000 or (p not in self.exposures and len(self.exposures)>=10000):raise ValueError('trade observation cap')
                    self.exposures[p]=a;self.trade_events.append((ep,seq,kind,p,a))
            else:raise ValueError('unknown frame')
        except Exception:
            self.held=True;self.active.clear();self.exposures.clear();self.account_seen=False;self.o=Orchestrator();raise
    def eof(self):
        valid=not self.held and not self.active and self.seen=={'F','T'}
        self.active.clear();self.exposures.clear();self.account_seen=False;self.o=Orchestrator()
        return valid

def run(binary,config,timeout=35):
    r,w=os.pipe();consumer=Consumer();errors=[];clean=[False]
    def reader():
        try:
            with os.fdopen(r,'rb') as f:
                while True:
                    line=f.readline(482)
                    if not line:break
                    consumer.push(line)
            clean[0]=consumer.eof()
        except Exception as e:errors.append(type(e).__name__);consumer.eof()
    th=threading.Thread(target=reader)
    try:
        p=subprocess.Popen([str(binary),str(config),str(w)],pass_fds=(w,),stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    except BaseException:os.close(r);os.close(w);raise
    os.close(w);th.start()
    try:out,err=p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:p.kill();out,err=p.communicate();errors.append('TIMEOUT')
    th.join(5)
    if th.is_alive():raise RuntimeError('pipe did not close')
    code=p.returncode if clean[0] and not errors else 2
    return subprocess.CompletedProcess(p.args,code,out,err),consumer,clean[0] and not errors
