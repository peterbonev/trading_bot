"""Read-only local fixture process supervisor. No broker authentication or order channel."""
import os,subprocess,threading,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'r147'),str(ROOT/'r142')]
from orchestrator import Orchestrator,Quote,timestamp,ExposureEvidence
from r149.portfolio import Portfolio,integer
class Consumer:
    def __init__(self,forecast_scheduler=None,admission=None):
        self.o=Orchestrator();self.active={};self.seen=set();self.high={};self.quotes=[];self.exposures={};self.trade_events=[];self.account_seen=False;self.ends=[];self.candles=0;self.held=False;self.portfolio=Portfolio();self.alerts=[];self.last_receipt=-1;self.forecast_scheduler=forecast_scheduler;self.forecast_failures=0;self.admission=admission;self.shadow_decisions=[];self.admission_failures=0
    def invalidate(self):
        if self.admission is not None:self.admission.reset()
        if self.forecast_scheduler is not None:self.forecast_scheduler.reset()
        for symbol in self.o.positions:
            self.alerts.append(dict(symbol=symbol,reason='HOLD_UNKNOWN',execution_enabled=False))
        self.exposures.clear();self.account_seen=False;self.o=Orchestrator();self.portfolio=Portfolio()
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
                del self.active[c];self.ends.append((c,e,reason));self.invalidate()
            elif kind in ('W','U2','U3','ER'):
                c='F' if kind=='W' else 'T'
                if len(fields)!={'W':8,'U2':8,'U3':7,'ER':13}[kind]:raise ValueError('arity')
                ep,seq=map(int,fields[1:3])
                if self.ends or self.active.get(c)!=ep or seq<=self.high[c]:raise ValueError('epoch/seq')
                self.high[c]=seq
                receipt=integer(fields[-1])
                if receipt<self.last_receipt:raise ValueError('global receipt regression')
                self.last_receipt=receipt
                if kind=='W':
                    q=Quote(ep,seq,fields[3],timestamp(fields[4]),integer(fields[5],1),integer(fields[6],1))
                    if len(self.quotes)>=100000:raise ValueError('fixture observation cap')
                    exp=self.portfolio.exposures.get(q.symbol);acct=self.portfolio.account
                    evidence=None
                    if exp is not None and acct is not None and 'T' in self.active and 0<=receipt-acct.receipt<=5000 and 0<=receipt-exp.receipt<=5000:
                        evidence=ExposureEvidence(exp.amount,self.active['T'],True,True,0)
                    r=self.o.push(q,evidence);self.candles+=len(r['candles']);self.quotes.append(q)
                    self.alerts.extend(r['alerts'])
                    if self.forecast_scheduler is not None:
                        try:self.forecast_scheduler.push(ep,q.symbol,r['candles'])
                        except Exception:self.forecast_failures+=1;self.forecast_scheduler.reset()
                    if self.admission is not None:
                        try:
                            decisions=self.admission.push(q,r['candles'],self.o.tech[q.symbol].candidates,receipt)
                            self.shadow_decisions.extend(decisions)
                            if len(self.shadow_decisions)>1000:del self.shadow_decisions[:-1000]
                        except Exception:self.admission_failures+=1;self.admission.reset()
                else:
                    if len(self.trade_events)>=100000:raise ValueError('trade observation cap')
                    event=self.portfolio.apply(kind,fields[3:])
                    self.trade_events.append((ep,seq,kind,event))
                    self.account_seen=self.portfolio.account is not None
                    self.exposures={p:x.amount for p,x in self.portfolio.exposures.items()}
                    if kind=='U3':
                        symbol=fields[3];plan=self.o.positions.get(symbol)
                        if plan and event.amount==0:
                            self.alerts.append(dict(symbol=symbol,reason='FLAT_OBSERVED',execution_enabled=False))
                            self.o.positions.pop(symbol)
                        elif plan and event.amount!=plan.amount:
                            self.alerts.append(dict(symbol=symbol,reason='HOLD_UNKNOWN',execution_enabled=False))
            else:raise ValueError('unknown frame')
        except Exception:
            self.held=True;self.active.clear();self.invalidate();raise
    def eof(self):
        valid=not self.held and not self.active and self.seen=={'F','T'}
        self.active.clear();self.invalidate()
        return valid

def run(binary,config,timeout=35,forecast_scheduler=None,admission=None):
    r,w=os.pipe();consumer=Consumer(forecast_scheduler,admission);errors=[];clean=[False]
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
