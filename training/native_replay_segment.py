"""Offline native replay windows, with parent stream identity and ordinal mapping."""
import hashlib
from anonymous_stream import MAGIC, RECORD, records
from anonymous_ticks import need
from calendar_corpus import Calendar

U64=(1<<64)-1
FEEDS={'dukascopy':'dukascopy','histdata':'histdata-unknown-upstream','fxcm':'fxcm'}
BASES={'bid':0,'ask':1,'midpoint':2}

def uint(x):
    return type(x) is int and 0<x<=U64

def digest(x):
    return isinstance(x,str) and len(x)==64 and all(c in '0123456789abcdef' for c in x)

class HashReader:
    def __init__(self,source):
        self.source=source
        self.hash=hashlib.sha256()
    def read(self,n):
        b=self.source.read(n)
        self.hash.update(b)
        return b

def extract(source,sink,receipt,calendar,*,calendar_sha256,start,end,
            entry_parent_sequence,max_gap_ms,basis,source_id,instrument_id):
    """Scan entire parent, emit only requested single open-session window.

    Sink is disposable and must be discarded on ANY error. Caller verifies
    source receipts, calendar digest and identity, terms, warmup and entry
    signal causality. No data admission or upstream completeness claim.
    Local sequence is rebased; original parent ordinals remain in receipt.
    """
    need(source is not sink and isinstance(receipt,dict) and
         receipt.get('schema')=='TBQSEQ01' and receipt.get('provider') in FEEDS and
         receipt.get('source')==FEEDS[receipt['provider']] and
         isinstance(receipt.get('symbol'),str) and receipt['symbol'].strip() and
         digest(receipt.get('stream_sha256')) and uint(receipt.get('count')),
         'parent receipt')
    need(isinstance(calendar,Calendar) and digest(calendar_sha256) and
         uint(start) and uint(end) and start<end<=U64//60000 and
         calendar.start<=start<end<=calendar.end and
         any(a<=start<end<=b for a,b in calendar.sessions) and
         uint(entry_parent_sequence) and entry_parent_sequence<=receipt['count'] and
         uint(max_gap_ms) and basis in BASES and uint(source_id) and uint(instrument_id),
         'window identity/coverage')
    lo,hi=start*60000,end*60000
    reader=HashReader(source)
    h=hashlib.sha256()
    def emit(b):
        need(sink.write(b)==len(b),'short segment write')
        h.update(b)
    emit(MAGIC)
    count=parent_count=first=entry=entry_ms=0
    last=lo
    entry_quote=None
    for i,t,b,a in records(reader):
        parent_count=i
        need(i<=receipt['count'],'parent count overflow')
        if not lo<=t<hi:continue
        minute=t//60000
        need(t-last<=max_gap_ms and minute-last//60000<=1 and
             (count or minute==start),'missing minute or quote gap')
        if not count:first=i
        count+=1
        need(i==first+count-1,'noncontiguous parent ordinals')
        emit(RECORD.pack(count,t,b,a))
        last=t
        if i==entry_parent_sequence:
            need(minute==start,'entry must be in first minute')
            entry,entry_ms,entry_quote=count,t,(b,a)
    need(parent_count==receipt['count'] and
         reader.hash.hexdigest()==receipt['stream_sha256'],'parent count/digest mismatch')
    need(0<entry<count and last//60000==end-1 and hi-last<=max_gap_ms,
         'missing entry, post-entry event or tail coverage')
    return dict(schema='TBQSEQ01',provider=receipt['provider'],source=receipt['source'],
                symbol=receipt['symbol'],parent_sha256=receipt['stream_sha256'],
                parent_count=parent_count,parent_first_sequence=first,
                parent_last_sequence=first+count-1,parent_entry_sequence=entry_parent_sequence,
                stream_sha256=h.hexdigest(),calendar_id=calendar.identity,
                calendar_sha256=calendar_sha256,max_gap_ms=max_gap_ms,
                entry_ms=entry_ms,entry_bid=entry_quote[0],entry_ask=entry_quote[1],
                plan=dict(start=start,end=end,entry_sequence=entry,expected_rows=count,
                          source_id=source_id,instrument_id=instrument_id,basis=BASES[basis]),
                execution_qualified=False)
