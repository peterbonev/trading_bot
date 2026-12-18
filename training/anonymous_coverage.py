"""Structural calendar audit of TBQSEQ01, not source authentication."""
from bisect import bisect_right
from anonymous_ticks import need
from anonymous_stream import records


def audit(source, calendar, start, end, max_gap_ms):
    """UTC minute range [start,end), verified caller-owned Calendar.

    Audit the observed stream once. Do not equate minute presence or local
    sequence continuity with complete upstream quote delivery. Scheduled
    closures do not count as gaps; each session's edge coverage is included.
    """
    need(type(start) is int and type(end) is int and calendar.start<=start<end<=calendar.end
         and type(max_gap_ms) is int and max_gap_ms>0,'audit bounds')
    sessions=tuple((max(start,a)*60000,min(end,b)*60000) for a,b in calendar.sessions
                   if max(start,a)<min(end,b))
    starts=tuple(a for a,_ in sessions)
    expected=sum((b-a)//60000 for a,b in sessions)
    count=observed=largest=0
    prev_min=-1
    last_session=-1
    last_ms=0
    for seq,t,bid,ask in records(source):
        i=bisect_right(starts,t)-1
        need(i>=0 and t<sessions[i][1],'quote outside scheduled coverage')
        if i!=last_session:
            if last_session>=0:largest=max(largest,sessions[last_session][1]-last_ms)
            for j in range(last_session+1,i):largest=max(largest,sessions[j][1]-sessions[j][0])
            largest=max(largest,t-sessions[i][0])
        else:largest=max(largest,t-last_ms)
        minute=t//60000
        if minute!=prev_min:observed+=1
        prev_min,last_session,last_ms=minute,i,t
        count=seq
    if last_session>=0:largest=max(largest,sessions[last_session][1]-last_ms)
    for i in range(last_session+1,len(sessions)):largest=max(largest,sessions[i][1]-sessions[i][0])
    missing=expected-observed
    return dict(calendar_id=calendar.identity,quotes=count,expected_open_minutes=expected,
                observed_open_minutes=observed,missing_open_minutes=missing,
                scheduled_closed_minutes=end-start-expected,max_open_gap_ms=largest,
                structural_ready=expected>0 and missing==0 and largest<=max_gap_ms,
                execution_qualified=False)


def completed_m1(source, calendar, start, end, basis):
    """Caller has validated source, full observation window and final watermark.
    No synthetic bars; preserve same-ms source order; never use future quotes.
    """
    from calendar_corpus import tick_bars
    need(basis in ('bid','ask','midpoint'),'fixed price basis')
    return tick_bars(((t*1000000,b if basis=='bid' else a if basis=='ask' else b+(a-b)*.5)
                      for _,t,b,a in records(source)),calendar,start,end)
