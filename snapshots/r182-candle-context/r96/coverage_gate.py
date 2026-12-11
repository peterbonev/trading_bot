"""R96: offline historical coverage audit. No market or trading authorization."""
import argparse
import bisect
import hashlib
import json
from pathlib import Path

M = 60000
DAY = 1440*M
FRAMES = {'M1':1,'M5':5,'M15':15,'H1':60,'H4':240,'D1':1440}
COUNTS = ('bid_updates','ask_updates','mid_samples','missing_events','stale_events','crossed_events','ambiguous_batches','observed_minutes','mid_minutes','minutes')
PRICE = ('bid','ask','mid2')


def require(ok, message):
    if not ok: raise ValueError(message)


def integer(x): return type(x) is int


def sha(raw): return hashlib.sha256(raw).hexdigest()


def pinned(path, expected):
    raw=Path(path).read_bytes()
    require(sha(raw)==expected,'reviewed evidence digest mismatch')
    return json.loads(raw)


def identity(obj): return tuple(obj[k] for k in ('venue','symbol','contract','start_ms','end_ms'))


def calendar(obj, header):
    require(obj['kind']=='R96_CALENDAR1' and identity(obj)==identity(header),'calendar identity mismatch')
    start,end=header['start_ms'],header['end_ms']; cursor=start; starts=[]; states=[]
    for r in obj['intervals']:
        a,b,state,source=r['start_ms'],r['end_ms'],r['state'],r['source']
        require(integer(a) and integer(b) and a==cursor and a<b<=end and a%M==b%M==0,'calendar gap/overlap or invalid boundary')
        require(state in ('OPEN','CLOSED','UNKNOWN') and isinstance(source,str) and source.strip(),'calendar state/source missing')
        starts.append(a);states.append(state);cursor=b
    require(cursor==end,'calendar incomplete')
    return lambda t: states[bisect.bisect_right(starts,t)-1]


def validate_bar(r, frame, start, end, scale):
    require(r['frame']==frame and r['start_ms']==start and r['end_ms']==end and r['available_at_ms']==end,'candle time/frame mismatch')
    require(r['price_scale']==scale and r['mid2_scale']==2*scale and r['market_coverage_verified'] is False,'candle scale/qualification mismatch')
    for k in COUNTS: require(integer(r[k]) and r[k]>=0,'invalid counter')
    for k,n in zip(PRICE,COUNTS[:3]):
        v=r[k];require((v is None)==(r[n]==0),'OHLC/count mismatch')
        if v is not None:
            require(isinstance(v,list) and len(v)==4 and all(integer(x) and x>0 for x in v),'invalid OHLC')
            o,h,l,c=v;require(l<=min(o,c)<=max(o,c)<=h,'invalid OHLC bounds')
    expected=(end-start)//M
    require(r['expected_minutes']==expected and r['full_window'] is (r['minutes']==expected) and r['all_minutes_mid_observed'] is (r['mid_minutes']==expected),'invalid coverage flags')
    require(0<=r['mid_minutes']<=r['observed_minutes']<=r['minutes']<=expected,'invalid minute counts')
    require(r['status']==('OBSERVED' if r['mid_samples'] else 'SIDE_ONLY' if r['observed_minutes'] else 'NO_EVENTS'),'invalid status')


def combine(acc,r):
    for k in PRICE:
        v=r[k]; x=acc[k]
        if v is not None: acc[k]=v.copy() if x is None else [x[0],max(x[1],v[1]),min(x[2],v[2]),v[3]]
    for k in COUNTS:acc[k]+=r[k]


def audit(path, calendar_path, calendar_sha, review_path=None, review_sha=None):
    cal=pinned(calendar_path,calendar_sha)
    with Path(path).open('rb') as f:
        h=hashlib.sha256(); whole=hashlib.sha256()
        def line(content=True):
            raw=f.readline();require(bool(raw),'truncated candle file');whole.update(raw)
            if content:h.update(raw)
            return json.loads(raw)
        head=line(); require(head['kind']=='R95_CANDLES1' and head['frame_alignment']=='UTC' and head['market_coverage_verified'] is False,'unsupported candle file')
        venue,symbol,contract,start,end=identity(head);scale=head['price_scale']
        require(venue in ('dukascopy_demo','pepperstone_demo') and head['paired'] is (venue=='dukascopy_demo') and integer(scale) and scale>0,'invalid candle identity')
        require(integer(start) and integer(end) and 0<=start<end and start%M==end%M==0,'invalid candle bounds')
        state=calendar(cal,head); counts=dict.fromkeys(FRAMES,0); acc={}
        quality=dict.fromkeys(('open_good','open_missing','open_side_only','open_degraded','closed','closed_with_events','unknown'),0)
        gap=longest=0
        for t in range(start,end,M):
            r=line();validate_bar(r,'M1',t,t+M,scale);counts['M1']+=1
            observed=int(bool(r['bid_updates'] or r['ask_updates'])); mid=int(bool(r['mid_samples']))
            require((r['minutes'],r['observed_minutes'],r['mid_minutes'])==(1,observed,mid),'invalid M1 counters')
            s=state(t)
            if s=='UNKNOWN': k='unknown'
            elif s=='CLOSED': k='closed_with_events' if observed else 'closed'
            elif not observed:k='open_missing'
            elif not mid:k='open_side_only'
            elif not r['bid_updates'] or not r['ask_updates'] or any(r[c] for c in ('missing_events','stale_events','crossed_events')):k='open_degraded'
            else:k='open_good'
            quality[k]+=1
            gap=gap+1 if k in ('open_missing','open_side_only','open_degraded') else 0;longest=max(longest,gap)
            for frame,n in list(FRAMES.items())[1:]:
                width=n*M;a=t//width*width;b=a+width
                x=acc.setdefault(frame,{**dict.fromkeys(PRICE),**dict.fromkeys(COUNTS,0)})
                combine(x,r)
                if t+M==b:
                    higher=line();validate_bar(higher,frame,a,b,scale);counts[frame]+=1
                    require(all(higher[k]==x[k] for k in (*PRICE,*COUNTS)),'higher timeframe differs from M1 aggregation')
                    del acc[frame]
        footer=line(False);require(footer['kind']=='END' and footer['counts']==counts and footer['content_sha256']==h.hexdigest() and not f.read(1),'footer/count/hash/trailing data mismatch')
    candle_sha=whole.hexdigest()
    reasons=[]
    if end-start<120*DAY:reasons.append('LESS_THAN_120_CALENDAR_DAYS')
    if not quality['open_good']:reasons.append('NO_USABLE_OPEN_MINUTES')
    for k in ('open_missing','open_side_only','open_degraded','closed_with_events','unknown'):
        if quality[k]:reasons.append(k.upper())
    # The caller must independently obtain and pin this review. A digest is not a signature.
    if review_path is None or review_sha is None:reasons.append('INDEPENDENT_REVIEW_MISSING')
    else:
        review=pinned(review_path,review_sha)
        require(review['kind']=='R96_REVIEW1' and identity(review)==identity(head) and review['candle_sha256']==candle_sha and review['calendar_sha256']==calendar_sha,'review identity/digest mismatch')
        for k in ('authenticated_demo_provenance','contract_units_reviewed','calendar_reviewed','sampling_policy_reviewed','page_lineage_reviewed'):
            if review.get(k) is not True:reasons.append(k.upper()+'_MISSING')
    return {'kind':'R96_AUDIT1','identity':list(identity(head)),'candle_sha256':candle_sha,'calendar_sha256':calendar_sha,'review_sha256':review_sha,'counts':counts,'quality_minutes':quality,'longest_bad_open_run_minutes':longest,'decision':'HOLD' if reasons else 'OFFLINE_REPLAY_ELIGIBLE','reasons':reasons,'live_trading_authorized':False}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('candles','calendar','calendar-sha','output'):p.add_argument('--'+k,required=True)
    p.add_argument('--review');p.add_argument('--review-sha');a=p.parse_args()
    r=audit(a.candles,a.calendar,a.calendar_sha,a.review,a.review_sha)
    with Path(a.output).open('x') as out:json.dump(r,out,indent=2);out.write('\n')
    print(r['decision'],r['reasons'])
    raise SystemExit(2 if r['decision']=='HOLD' else 0)
