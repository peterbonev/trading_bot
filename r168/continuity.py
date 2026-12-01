"""Calendar-aware diagnostic warmup. No orders, model inference or market qualification."""
from bisect import bisect_right
from collections import Counter
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
from r167.replay import Quote, encoded, interval, sources, MINUTE, FRAMES, TECH_FRAMES
from r147.events import Indicators, Engine, Bar, evidence, admit, SCALE, blank, add, merge, finish, COUNTS


def require(ok,why):
    if not ok:raise ValueError(why)


class Calendar:
    def __init__(self,raw,sha,symbol,start,end):
        require(isinstance(raw,bytes) and len(raw)<=8*1024*1024 and hashlib.sha256(raw).hexdigest()==sha,'CALENDAR_DIGEST')
        obj=json.loads(raw);require(obj['kind']=='R168_CALENDAR1' and (obj['venue'],obj['symbol'],obj['start_ms'],obj['end_ms'])==('histdata_generic_ascii_ticks',symbol,start,end),'CALENDAR_IDENTITY')
        require(type(start) is int and type(end) is int and 0<=start<end and start%MINUTE==end%MINUTE==0,'CALENDAR_RANGE')
        self.sha=sha;self.symbol=symbol;self.start=start;self.end=end;self.starts=[];self.states=[];cursor=start
        for row in obj['intervals']:
            a,b,state=row['start_ms'],row['end_ms'],row['state']
            require(type(a) is int and type(b) is int and a==cursor<b<=end and a%MINUTE==b%MINUTE==0,'CALENDAR_PARTITION')
            require(state in ('OPEN','CLOSED','UNKNOWN') and isinstance(row['source'],str) and bool(row['source'].strip()),'CALENDAR_STATE')
            self.starts.append(a);self.states.append(state);cursor=b
        require(cursor==end,'CALENDAR_INCOMPLETE')
    def state(self,t):
        require(self.start<=t<self.end,'CALENDAR_OUTSIDE');return self.states[bisect_right(self.starts,t)-1]


class Technical:
    """Keep EMA/Wilder history across reviewed closures; keep actual UTC timestamps.
    Mixed open/closed bars are skipped, not given equal weight as full bars.
    Original structural engine resets on H1 skips; no stale feature substitution.
    """
    def __init__(self):
        self.ind={f:Indicators(f) for f in TECH_FRAMES};self.features={f:{} for f in TECH_FRAMES};self.engine=Engine();self.count=Counter()
    def reset(self,f):
        self.ind[f]=Indicators(f);self.features[f]={};self.count[f+'_invalidations']+=1
        if f=='H1':self.engine=Engine()
    def push(self,rows):
        hour=None;at=rows[0]['end_ms'];observed=rows[0]['observed_at_ms'];out=[]
        for r in rows:
            f=r['frame']
            if f not in TECH_FRAMES:continue
            self.features[f]={}
            if r['quality']=='INVALID':self.reset(f);continue
            if r['quality']!='FULL_OPEN':
                self.count[f+'_closure_skips']+=1
                if f=='H1':self.engine=Engine()
                continue
            v=tuple(p/r['mid2_scale'] for p in r['mid2']);x=self.ind[f].push(at,*v);self.features[f]={at:x}
            self.count[f+'_valid_bars']+=1
            if x.regime:self.count[f+'_regime']+=1
            if x.momentum is not None:self.count[f+'_momentum']+=1
            if f=='H1':hour=Bar(at,*v)
        if hour:
            x=self.features['H1'][at]
            if x.atr and x.atr>0:
                for event in self.engine.update(hour,x.atr):
                    e=evidence(at,self.features)
                    if e and (s:=admit(event,e)) and observed-at<=MINUTE:
                        out.append(dict(at=at,observed_at_ms=observed,sleeve=s,ratio=event.ratio,execution_enabled=False))
        return out


def scan(records,symbol,start,evaluate,end,calendar,*,on_batch=None):
    interval(start,evaluate,end);require((calendar.symbol,calendar.start,calendar.end)==(symbol,start,end),'CALENDAR_BINDING')
    label=symbol[:3]+'/'+symbol[3:];tech=Technical();m=blank(start,start+MINUTE);m['minutes']=1
    acc={};counts=Counter();quality=Counter();h=hashlib.sha256();th=hashlib.sha256();last=None;seq=0;bad_run=False
    for item in records:
        require(isinstance(item,(tuple,list)) and len(item)==3 and all(type(x) is int for x in item),'TICK')
        t,b,a=item;require(start<=t<end and (last is None or t>=last),'TIME_ORDER');seq+=1;Quote(1,seq,label,t,b,a).validate()
        require(calendar.state(t)!='CLOSED','TICK_DURING_CLOSURE')
        if t==last:counts['duplicate_timestamps']+=1
        last=t;counts['ticks']+=1
        while m['end_ms']<=t:
            state=calendar.state(m['start_ms']);seen=bool(m['mid_samples']);batch=[]
            k='OPEN_OBSERVED' if state=='OPEN' and seen else 'OPEN_MISSING' if state=='OPEN' else state
            counts[k]+=1
            bad=k in ('OPEN_MISSING','UNKNOWN')
            if bad and not bad_run:
                for f in TECH_FRAMES:tech.reset(f)
                counts['unexpected_gap_invalidations']+=1
            bad_run=bad
            if m['start_ms']>=evaluate:counts['eval_'+k]+=1
            for f,n in FRAMES.items():
                span=n*MINUTE;at=m['start_ms']//span*span;v,c=acc.setdefault(f,(blank(at,at+span),Counter()))
                for key in ('bid','ask','mid2'):v[key]=merge(v[key],m[key])
                for key in COUNTS:v[key]+=m[key]
                c[k]+=1
                if m['end_ms']==v['end_ms']:
                    r=finish(v,f,SCALE);del acc[f]
                    if not r['full_window'] or c['OPEN_MISSING'] or c['UNKNOWN']:q='INVALID'
                    elif c['CLOSED']==n:q='CLOSED'
                    elif c['CLOSED']:q='MIXED_CLOSED'
                    else:q='FULL_OPEN'
                    r.update(quality=q,calendar_counts=dict(c),observed_at_ms=t,diagnostic_only=True,execution_enabled=False)
                    quality[f+'_'+q]+=1;h.update(encoded(r));batch.append(r)
            if batch:
                noms=tech.push(batch)
                if calendar.state(t)!='OPEN':noms=[]
                counts['nominations']+=len(noms)
                for r in batch:
                    f=r['frame'];x=tech.features.get(f,{}).get(r['end_ms'])
                    if x is not None:th.update(encoded(dict(frame=f,feature=asdict(x),observed_at=t)))
                for n in noms:th.update(encoded(n))
                if on_batch is not None:
                    from copy import deepcopy
                    on_batch(deepcopy(batch),Quote(1,seq,label,t,b,a),calendar.state(t)=='OPEN')
            at=m['end_ms'];m=blank(at,at+MINUTE);m['minutes']=1
        for key,p in (('bid',b),('ask',a),('mid2',b+a)):m[key]=add(m[key],p)
        for key in ('bid_updates','ask_updates','mid_samples'):m[key]+=1
        m['observed_minutes']=m['mid_minutes']=1
    counts['unfinalized_minutes']=(end-m['start_ms'])//MINUTE
    counts['terminal_higher_windows']=len(acc)
    return dict(kind='R168_CONTINUITY1',symbol=symbol,start_ms=start,evaluation_start_ms=evaluate,end_ms=end,calendar_sha256=calendar.sha,
                counts=dict(counts),quality=dict(quality),technical=dict(tech.count),candle_sha256=h.hexdigest(),technical_sha256=th.hexdigest(),
                calendar_independently_reviewed=False,data_qualified=False,forecast_qualified=False,execution_enabled=False,admission='HOLD')


def run(directory,symbol,pins,start,evaluate,end,calendar_path,calendar_sha,*,on_batch=None):
    cal=Calendar(Path(calendar_path).read_bytes(),calendar_sha,symbol,start,end)
    records,receipts=sources(directory,symbol,pins,start,evaluate,end)
    out=scan(records,symbol,start,evaluate,end,cal,on_batch=on_batch);out['source_receipts_sha256']=hashlib.sha256(encoded(receipts)).hexdigest();return out


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('directory','symbol','pins','calendar','calendar-sha'):p.add_argument('--'+k,required=True)
    for k in ('start-ms','evaluation-start-ms','end-ms'):p.add_argument('--'+k,required=True,type=int)
    a=p.parse_args();print(json.dumps(run(a.directory,a.symbol,json.loads(Path(a.pins).read_text()),a.start_ms,a.evaluation_start_ms,a.end_ms,a.calendar,a.calendar_sha),sort_keys=True,indent=2))
