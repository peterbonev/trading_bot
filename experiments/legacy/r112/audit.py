"""Independent R111 semantic audit. No strategy admission or market coverage claim."""
import argparse
import hashlib
import json
from collections import Counter, deque
from pathlib import Path
from r108.coverage import M, DAY, canonical, calendar, windows, sha
from r110.bridge import pinned, replay, require

FRAMES = {'M1':1,'M5':5,'M15':15,'H1':60,'H4':240,'D1':1440}
COUNTS = ('minutes','missing_minutes','empty_page_minutes','silent_minutes','snapshots','unavailable','crossed','unknown_flags','flag_conflict','bid_updates','ask_updates','trade_only','unknown_age','stale','mid_samples','mid_minutes')
PRICES = ('bid','ask','mid2')


def ohlc(values):
    return [values[0],max(values),min(values),values[-1]] if values else None


def reference_minutes(events, plan, age):
    """Independent reducer: group ticks by minute; use last flagged observation per side."""
    it=iter(events); event=next(it,None); last=[None,None]; prev=None
    for a,b in windows(plan):
        require(event is not None and event[:3]==('PAGE',a,b),'bad page sequence')
        state=event[3];event=next(it,None)
        for t in range(a,b,M):
            c=Counter();c['minutes']=1; values={k:[] for k in PRICES}
            while event is not None and event[0]!='PAGE' and event[1]<t+M:
                status,ts,bid,ask,flags=event
                require(state=='RETURNED' and t<=ts<b,'bad tick time')
                c['snapshots']+=1
                bad={'UNAVAILABLE':'unavailable','CROSSED':'crossed','UNKNOWN_FLAGS':'unknown_flags'}.get(status)
                if bad is None:
                    require(status=='QUOTE_SNAPSHOT','bad event status')
                    if prev is not None and any(x!=y and not flags&mask for x,y,mask in zip((bid,ask),prev,(2,4))):bad='flag_conflict'
                if bad:
                    c[bad]+=1;last=[None,None];prev=None
                else:
                    prev=(bid,ask)
                    for i,(name,price,mask) in enumerate(zip(PRICES,(bid,ask),(2,4))):
                        if flags&mask:
                            values[name].append(price);last[i]=ts;c[name+'_updates']+=1
                    changed=bool(flags&6)
                    if not changed:c['trade_only']+=1
                    if None in last:c['unknown_age']+=1
                    elif max(ts-x for x in last)>age:c['stale']+=1
                    elif changed:values['mid2'].append(bid+ask);c['mid_samples']+=1
                event=next(it,None)
            if not c['snapshots']:
                c[{'MISSING':'missing_minutes','EMPTY':'empty_page_minutes','RETURNED':'silent_minutes'}[state]]=1
                last=[None,None];prev=None
            c['mid_minutes']=int(bool(values['mid2']))
            yield dict(start_ms=t,end_ms=t+M,**{k:c[k] for k in COUNTS},**{k:ohlc(v) for k,v in values.items()})
    require(event is None,'trailing binary event')


def higher(rows, start, end):
    result=dict(start_ms=start,end_ms=end)
    for key in COUNTS:result[key]=sum(x[key] for x in rows)
    for key in PRICES:
        v=[x[key] for x in rows if x[key] is not None]
        result[key]=[v[0][0],max(x[1] for x in v),min(x[2] for x in v),v[-1][3]] if v else None
    return result


def decorate(row, frame, scale):
    n=FRAMES[frame]
    return dict(**row,frame=frame,available_at_ms=row['end_ms'],price_scale=scale,mid2_scale=2*scale,
                full_window=row['minutes']==n,all_minutes_mid_observed=row['mid_minutes']==n,market_coverage_verified=False)


def audit(root, binary_sha, candle_path, candle_sha, calendar_path, calendar_sha, coverage_path, age):
    require(type(age) is int and age>=0,'invalid quote age')
    m=pinned(root/'manifest.json',binary_sha);p=m['plan'];scale=m['price_scale'];psha=sha(canonical(p))
    cal=pinned(calendar_path,calendar_sha)
    require(cal==calendar(p,cal['intervals']) and sha(canonical(cal))==calendar_sha,'calendar identity or encoding mismatch')
    cov=pinned(coverage_path,m['audit_sha256'])
    require(cov['kind']=='R108_COVERAGE_DIAGNOSTIC1' and cov['plan_sha256']==psha and cov['calendar_sha256']==calendar_sha and cov['strategy_admission']=='HOLD' and cov['market_coverage_verified'] is False,'coverage lineage mismatch')
    pins={f"{e['meta']['start_ms']}-{e['meta']['end_ms']}.json":e['meta']['source_sha256'] for e in m['pages'] if e['meta']['state']!='MISSING'}
    require(pins==cov['page_sha256'],'native inventory mismatch')
    quality=Counter(); native=Counter(); totals=Counter();counts=Counter();recent=deque(maxlen=1440)
    intervals=iter(cal['intervals']); interval=next(intervals);gap=longest=0
    content=hashlib.sha256();whole=hashlib.sha256()
    with candle_path.open('rb') as f:
        def expect(obj, footer=False):
            raw=f.readline();require(raw==canonical(obj)+b'\n','candle semantic or canonical mismatch')
            whole.update(raw)
            if not footer:content.update(raw)
        expect(dict(kind='R111_MT5_CANDLES1',plan=p,binary_manifest_sha256=binary_sha,price_scale=scale,max_age_ms=age,frame_alignment='UTC',market_coverage_verified=False,strategy_admission='HOLD'))
        for minute in reference_minutes(replay(root,binary_sha),p,age):
            t=minute['start_ms'];end=minute['end_ms'];recent.append(minute)
            totals.update({k:minute[k] for k in COUNTS});counts['M1']+=1
            expect(decorate(minute,'M1',scale))
            while t>=interval['end_ms']:interval=next(intervals)
            s=interval['state'];obs=minute['snapshots']>0;missing=bool(minute['missing_minutes'])
            native['unknown' if s=='UNKNOWN' else s.lower()+('_observed' if obs else '_missing_page' if missing else '_empty')]+=1
            if s=='UNKNOWN':q='unknown'
            elif s=='CLOSED':q='closed_observed' if obs else 'closed_missing_page' if missing else 'closed_empty'
            elif missing:q='open_missing_page'
            elif not obs:q='open_empty'
            elif not minute['mid_samples']:q='open_no_fresh_mid'
            elif not minute['bid_updates'] or not minute['ask_updates'] or any(minute[k] for k in ('unavailable','crossed','unknown_flags','flag_conflict','unknown_age','stale')):q='open_degraded'
            else:q='open_good'
            quality[q]+=1;gap=gap+1 if q.startswith('open_') and q!='open_good' else 0;longest=max(longest,gap)
            for frame,n in list(FRAMES.items())[1:]:
                if end%(n*M)==0:
                    a=end-n*M;rows=[r for r in recent if r['start_ms']>=a]
                    expect(decorate(higher(rows,a,end),frame,scale));counts[frame]+=1
        expected_minutes=(p['end_ms']-p['start_ms'])//M
        require(totals['minutes']==expected_minutes and sum(quality.values())==expected_minutes,'minute grid mismatch')
        require(dict(native)=={k:v for k,v in cov['quality_minutes'].items() if v},'calendar/native reconciliation mismatch')
        expect(dict(kind='END',counts={k:counts[k] for k in FRAMES},minute_totals={k:totals[k] for k in COUNTS},content_sha256=content.hexdigest()),True)
        require(not f.read(1) and whole.hexdigest()==candle_sha,'trailing bytes or candle pin mismatch')
    reasons=['AUTHENTICATED_HISTORY_AND_INDEPENDENT_EXECUTION_REVIEW_REQUIRED']
    if p['end_ms']-p['start_ms']<120*DAY:reasons.append('LESS_THAN_120_DAYS')
    if not quality['open_good']:reasons.append('NO_GOOD_OPEN_MINUTES')
    reasons.extend(k.upper() for k,v in sorted(quality.items()) if v and k not in ('open_good','closed_empty'))
    return dict(kind='R112_MT5_AUDIT1',plan=p,binary_manifest_sha256=binary_sha,candle_sha256=candle_sha,calendar_sha256=calendar_sha,coverage_sha256=m['audit_sha256'],max_age_ms=age,counts=dict(counts),quality_minutes=dict(quality),longest_bad_open_run_minutes=longest,decision='DIAGNOSTIC_RECONCILIATION_PASS',strategy_admission='HOLD',market_coverage_verified=False,reasons=reasons)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('root','candles','calendar','coverage'):p.add_argument('--'+k,type=Path,required=True)
    for k in ('binary-sha','candle-sha','calendar-sha'):p.add_argument('--'+k,required=True)
    p.add_argument('--max-age-ms',type=int,required=True)
    a=p.parse_args();print(json.dumps(audit(a.root,a.binary_sha,a.candles,a.candle_sha,a.calendar,a.calendar_sha,a.coverage,a.max_age_ms),indent=2))


if __name__=='__main__':main()
