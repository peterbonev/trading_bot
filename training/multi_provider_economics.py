"""A169A.12h.8e.7: offline multi-feed qualification contracts.

No market data authentication, native execution or order authority. All times
are UTC minutes except native quote/settlement milliseconds. A report is a
diagnostic, never a production or HF-X admission decision.
"""
from collections import deque
from dataclasses import dataclass
import math
from anonymous_coverage import audit, completed_m1
from native_replay_segment import HashReader, FEEDS
from provider_corpus import canonical, sha, digest, SYMBOLS, BASES
from calendar_corpus import Calendar

ARMS=('fixed','pc_only','mbv_only','combined')
REGIMES=('low','medium','high')
SPLITS=('train','calibration','test')
KNOWN_LINEAGES={'dukascopy','fxcm'}

def need(ok,msg):
    if not ok:
        raise ValueError(msg)

def integer(x):
    return type(x) is int and 0<x<2**64

def real(x):
    return type(x) in (float,int) and math.isfinite(x)

def pin(x):
    return sha(canonical(x))

@dataclass(frozen=True)
class Partition:
    start: int
    train_end: int
    calibration_end: int
    end: int
    embargo: int

    def __post_init__(self):
        need(all(integer(x) for x in (self.start,self.train_end,self.calibration_end,self.end))
             and self.start<self.train_end<self.calibration_end<self.end
             and type(self.embargo) is int and self.embargo>=0
             and self.train_end+self.embargo<self.calibration_end
             and self.calibration_end+self.embargo<self.end, 'partition chronology')

    def bounds(self,split):
        need(split in SPLITS,'partition name')
        return dict(train=(self.start,self.train_end),
                    calibration=(self.train_end+self.embargo,self.calibration_end),
                    test=(self.calibration_end+self.embargo,self.end))[split]

    def assign(self,dependency,origin,deadline):
        # Recursive observer state must restart within the chosen fold.
        # Deadline is exclusive upper boundary for all prospective outcomes.
        need(all(integer(x) for x in (dependency,origin,deadline)) and
             dependency<origin<deadline,'dependency chronology')
        for s in SPLITS:
            a,b=self.bounds(s)
            if a<=dependency<origin<deadline<b:
                return s
        return None

    @property
    def identity(self):
        return pin(dict(schema='TBPURGED01',**vars(self)))

def manifest(receipt,source,calendar,partition,*,source_id,instrument_id):
    """Verify one provider receipt against actual stream bytes; consumes source.

    Caller must independently review archive evidence, terms and upstream
    identity. Structural validation must not be relabeled market qualification.
    """
    need(isinstance(receipt,dict) and isinstance(calendar,Calendar) and
         isinstance(partition,Partition),'manifest inputs')
    provider=receipt.get('provider')
    symbol=receipt.get('symbol')
    basis=receipt.get('price_basis')
    s=receipt.get('stream',{})
    need(provider in FEEDS and symbol in SYMBOLS and basis in BASES and
         receipt.get('schema')=='TBPROVIDERCORPUS01' and
         receipt.get('status')=='STRUCTURAL_PASS' and receipt.get('blockers')==[] and
         receipt.get('lineage')==FEEDS[provider] and
         isinstance(s,dict) and s.get('schema')=='TBQSEQ01' and
         s.get('source')==FEEDS[provider] and s.get('provider')==provider and
         s.get('symbol')==symbol and digest(s.get('stream_sha256')) and
         integer(s.get('count')) and integer(source_id) and integer(instrument_id),
         'provider receipt')
    a,b=receipt.get('start'),receipt.get('end')
    need(integer(a) and integer(b) and calendar.start<=a<=partition.start<
         partition.end<=b<=calendar.end and b-a>=120*1440 and
         integer(receipt.get('max_gap_ms')),'corpus bounds/duration')
    cp=pin(dict(identity=calendar.identity,start=calendar.start,end=calendar.end,
                sessions=calendar.sessions))
    need(receipt.get('calendar_sha256')==cp and
         digest(receipt.get('calendar_evidence_sha256')) and digest(receipt.get('profile_sha256'))
         and isinstance(receipt.get('receipt_sha256'),list) and receipt['receipt_sha256']
         and all(digest(x) for x in receipt['receipt_sha256']), 'evidence pins')
    reader=HashReader(source)
    coverage=audit(reader,calendar,a,b,receipt['max_gap_ms'])
    need(coverage==receipt.get('coverage') and coverage['structural_ready'] and
         coverage['quotes']==s['count'] and reader.hash.hexdigest()==s['stream_sha256'],
         'stream/coverage mismatch')
    return dict(schema='TBMULTICORPUS01',provider=provider,lineage=FEEDS[provider],
                symbol=symbol,basis=basis,source_id=source_id,instrument_id=instrument_id,
                receipt_sha256=pin(receipt),stream_sha256=s['stream_sha256'],
                calendar_sha256=cp,calendar_id=calendar.identity,partition_sha256=partition.identity,
                start=a,end=b,count=s['count'],status='STRUCTURAL_PASS',
                source_authenticated=False,execution_qualified=False)

def corpus_set(manifests,partition):
    """One corpus per feed/instrument, no duplicate stream or native source ID."""
    need(isinstance(partition,Partition) and manifests,'corpus set')
    rows=sorted(manifests,key=lambda x:(x['symbol'],x['provider']))
    keys=set()
    streams=set()
    ids=set()
    instruments={}
    reverse={}
    feeds={}
    reverse_feeds={}
    for m in rows:
        k=(m['provider'],m['symbol'])
        native=(m['source_id'],m['instrument_id'])
        need(m['schema']=='TBMULTICORPUS01' and m['status']=='STRUCTURAL_PASS' and
             m['provider'] in FEEDS and m['lineage']==FEEDS[m['provider']] and
             m['symbol'] in SYMBOLS and m['basis'] in BASES and
             m['partition_sha256']==partition.identity and
             digest(m['stream_sha256']) and integer(native[0]) and integer(native[1]) and
             k not in keys and m['stream_sha256'] not in streams and native not in ids,
             'duplicate/inconsistent corpus')
        need(instruments.setdefault(m['symbol'],native[1])==native[1] and
             reverse.setdefault(native[1],m['symbol'])==m['symbol'],'instrument ID mismatch')
        need(feeds.setdefault(m['provider'],native[0])==native[0] and
             reverse_feeds.setdefault(native[0],m['provider'])==m['provider'],'source ID mismatch')
        keys.add(k);streams.add(m['stream_sha256']);ids.add(native)
    return dict(schema='TBMULTISET01',partition_sha256=partition.identity,
                manifests=[pin(m) for m in rows],status='STRUCTURAL_PASS',
                data_qualified=False)

def volatility(bars,start,end,window=60):
    """Trailing RMS intrabar log ranges, only completed contiguous M1 bars.

    No closure jump is folded into this statistic. Reset on any wall-minute
    discontinuity; the first score requires a full new window. No future bar
    or partial bar is used. Yield (origin,dependency,score).
    """
    need(integer(start) and integer(end) and start<end and
         type(window) is int and 2<=window<=14400,'volatility bounds')
    q=deque(maxlen=window)
    last=start
    for b in bars:
        need(integer(b.end) and last<b.end<=end and
             all(real(x) and x>0 for x in (b.o,b.h,b.l,b.c)) and
             b.l<=min(b.o,b.c)<=max(b.o,b.c)<=b.h,'invalid M1')
        if b.end!=last+1:q.clear()
        q.append((math.log(b.h)-math.log(b.l))**2)
        last=b.end
        if len(q)==window:
            yield b.end,b.end-window,math.sqrt(math.fsum(q)/window)

def fit_thresholds(scores,partition,reference,window=60,min_samples=120):
    """Fit one frozen threshold pair per instrument, on reference train only."""
    a,b=partition.bounds('train')
    need(reference['partition_sha256']==partition.identity and
         type(window) is int and 2<=window<=14400 and
         type(min_samples) is int and min_samples>=3,'threshold policy')
    v=[];last=a
    for t,d,x in scores:
        need(a<=d<t<b and t>last and t-d==window and real(x) and x>=0,
             'non-training/duplicate volatility sample')
        v.append(x);last=t
    need(len(v)>=min_samples,'insufficient training volatility')
    v.sort()
    lo,hi=v[(len(v)-1)//3],v[2*(len(v)-1)//3]
    need(lo<hi,'degenerate volatility thresholds')
    return dict(schema='TBVOL01',symbol=reference['symbol'],basis=reference['basis'],
                reference_sha256=pin(reference),partition_sha256=partition.identity,
                window=window,samples=len(v),low=lo,high=hi,fit_end=b)

def classify(score,thresholds):
    need(real(score) and score>=0 and real(thresholds['low']) and
         real(thresholds['high']) and 0<=thresholds['low']<thresholds['high'],
         'volatility classification')
    return 'low' if score<=thresholds['low'] else 'high' if score>thresholds['high'] else 'medium'

def verified_volatility(source,m,calendar,partition,split,window=60):
    """Generate fold-local scores from the full verified parent stream.

    Does not emit any score until parent stream digest and count are checked.
    Caller supplies immutable seekable input positioned at start.
    """
    need(m['partition_sha256']==partition.identity and
         m['calendar_sha256']==pin(dict(identity=calendar.identity,start=calendar.start,
                                       end=calendar.end,sessions=calendar.sessions)),
         'volatility manifest identity')
    from anonymous_stream import records
    reader=HashReader(source)
    count=0
    for count,_,_,_ in records(reader):pass
    need(count==m['count'] and reader.hash.hexdigest()==m['stream_sha256'],'volatility stream pin')
    source.seek(0)
    a,b=partition.bounds(split)
    bars=completed_m1(source,calendar,m['start'],m['end'],m['basis'])
    return list(volatility((bar for bar in bars if a<bar.end<b),a,b,window))

def summarize(rows,*,min_pairs=30,min_days=10):
    """Paired complete-case descriptive stats, plus explicit missing counts.

    All attempted candidates retained in denominator. No imputed P&L,
    no compounding/portfolio return; net_bps is per-trade native net P&L.
    """
    need(type(min_pairs) is int and min_pairs>=1 and type(min_days) is int and min_days>=1,
         'sample policy')
    ok=[r for r in rows if r['net'] is not None]
    n=len(ok)
    days=len({r['entry_ms']//86400000 for r in ok})
    arms={}
    for i,name in enumerate(ARMS):
        v=[r['net'][i] for r in ok]
        delta=[r['net'][i]-r['net'][0] for r in ok]
        gains=math.fsum(x for x in v if x>0)
        losses=-math.fsum(x for x in v if x<0)
        arms[name]=dict(net_bps_sum=math.fsum(v) if n else None,
                        mean_bps=math.fsum(v)/n if n else None,
                        paired_delta_bps=math.fsum(delta)/n if n else None,
                        win_rate=sum(x>0 for x in v)/n if n else None,
                        profit_factor=gains/losses if losses else None)
    return dict(attempted=len(rows),complete=n,missing=len(rows)-n,days=days,arms=arms,
                eligible=n>=min_pairs and days>=min_days and n==len(rows))

def aggregate(manifests,partition,thresholds,roster,results,*,min_pairs=30,min_days=10):
    """Join predeclared candidates to native four-arm result exports.

    Roster IDs are unique per manifest. Missing results are counted. The
    candidate's full dependency/deadline interval must fit one fold. Roster
    contains causal volatility scores from the declared feed, not result
    realized volatility. External native adapter must bind entry ordinal,
    model/cost/config pins and verify score derivation before exporting.
    Results: native complete/evidence_complete and four tb_qr_result records.
    """
    corpus_set(manifests,partition)
    by={pin(m):m for m in manifests}
    need(set(thresholds)=={m['symbol'] for m in manifests},'threshold instrument scope')
    for symbol,t in thresholds.items():
        ref=by.get(t.get('reference_sha256'))
        need(ref and t['schema']=='TBVOL01' and t['symbol']==symbol==ref['symbol'] and
             t['partition_sha256']==partition.identity and t['basis']==ref['basis'] and
             t['fit_end']==partition.train_end and integer(t['window']) and
             all(m['basis']==t['basis'] for m in manifests if m['symbol']==symbol),
             'threshold identity/basis')
        classify(0,t)
    groups={(p,s,r):[] for p in by for s in SPLITS for r in REGIMES}
    candidates={}
    configs={}
    policies={}
    for c in roster:
        p=c['manifest_sha256']; m=by.get(p)
        key=(p,c['entry_sequence'])
        t=thresholds[m['symbol']] if m else None
        need(m and key not in candidates and integer(c['entry_sequence']) and
             c['entry_sequence']<=m['count'] and integer(c['entry_ms']) and
             integer(c['deadline_ms']) and c['entry_ms']<c['deadline_ms'] and
             c['origin']==c['entry_ms']//60000 and
             c['deadline']==(c['deadline_ms']+59999)//60000 and
             c['dependency']<=c['vol_dependency'] and
             c['origin']-c['vol_dependency']==t['window'] and
             c['threshold_sha256']==pin(t) and digest(c['replay_config_sha256']) and
             digest(c['segment_sha256']) and digest(c['comparison_policy_sha256']),'candidate identity')
        need(configs.setdefault(p,c['replay_config_sha256'])==c['replay_config_sha256'] and
             policies.setdefault(m['symbol'],c['comparison_policy_sha256'])==c['comparison_policy_sha256'],
             'nonuniform replay configuration/comparison policy')
        s=partition.assign(c['dependency'],c['origin'],c['deadline'])
        need(s is not None,'purged candidate cannot be evaluated')
        regime=classify(c['volatility'],t)
        candidates[key]=(c,s,regime)
    seen=set()
    values={}
    for x in results:
        key=(x['manifest_sha256'],x['entry_sequence'])
        need(key in candidates and key not in seen,'unexpected/duplicate result')
        c,_,_=candidates[key];seen.add(key)
        need(x['candidate_sha256']==pin(c) and x['replay_config_sha256']==c['replay_config_sha256']
             and x['segment_sha256']==c['segment_sha256'] and
             type(x['complete']) is bool and type(x['evidence_complete']) is bool and
             isinstance(x['result'],list) and len(x['result'])==4,'native result identity')
        if not (x['complete'] and x['evidence_complete']):continue
        need(all(y['status']==1 and real(y['net_bps']) and integer(y['close_ms']) and
                 c['entry_ms']<=y['close_ms']<=c['deadline_ms'] for y in x['result']),
             'invalid settled arm')
        values[key]=[y['net_bps'] for y in x['result']]
    for key,(c,s,r) in candidates.items():
        groups[(key[0],s,r)].append(dict(entry_ms=c['entry_ms'],net=values.get(key)))
    cells=[]
    for (p,s,r),rows in groups.items():
        cells.append(dict(manifest_sha256=p,provider=by[p]['provider'],symbol=by[p]['symbol'],
                          lineage=by[p]['lineage'],split=s,regime=r,
                          **summarize(rows,min_pairs=min_pairs,min_days=min_days)))
    robustness=[]
    for symbol in sorted(thresholds):
        for r in REGIMES:
            g=[c for c in cells if c['symbol']==symbol and c['split']=='test' and c['regime']==r
               and c['lineage'] in KNOWN_LINEAGES]
            for arm in ARMS:
                means=[c['arms'][arm]['mean_bps'] for c in g if c['eligible']]
                deltas=[c['arms'][arm]['paired_delta_bps'] for c in g if c['eligible']]
                full=len({c['lineage'] for c in g})>=2 and len(means)==len(g)
                positive=full and min(means)>0 and (arm=='fixed' or min(deltas)>0)
                robustness.append(dict(symbol=symbol,regime=r,arm=arm,
                    expected_lineages=sorted({c['lineage'] for c in g}),
                    eligible_lineages=sum(c['eligible'] for c in g),
                    worst_mean_bps=min(means) if means else None,
                    worst_delta_bps=min(deltas) if deltas else None,
                    diagnostic='POSITIVE_POINT_ESTIMATES' if positive else 'HOLD'))
    return dict(schema='TBECONMULTI01',partition_sha256=partition.identity,
                roster_sha256=pin(roster),thresholds_sha256=pin(thresholds),
                results_sha256=pin(results),cells=cells,robustness=robustness,
                data_qualified=False,economic_qualified=False,production_qualified=False)
