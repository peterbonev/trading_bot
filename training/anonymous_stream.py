"""Offline, one-feed ordered quote stream. No proof of upstream completeness."""
import hashlib
import math
import struct
from dataclasses import dataclass
from anonymous_ticks import decode, need

MAGIC = b'TBQSEQ01'
RECORD = struct.Struct('<QQdd')  # ordinal, UTC milliseconds, bid, ask

@dataclass(frozen=True)
class Archive:
    start_ms: int
    end_ms: int
    sha256: str
    raw: bytes
    options: dict


def assemble(provider, symbol, archives, sink):
    """Write to a disposable staging sink. Publish only after success.

    Caller certifies archive identity and requested coverage windows. Strict
    non-overlapping windows; preserve equal-ms records in original file order.
    Gaps are reported, never filled. Sampled/mixed Biquote excluded here.
    """
    need(provider in ('dukascopy','histdata','fxcm') and symbol, 'single archival feed')
    previous_end = previous_ms = count = 0
    feed = None
    missing_windows = []
    archive_receipts = []
    digest = hashlib.sha256()
    def write(data):
        need(sink.write(data) == len(data), 'short write')
        digest.update(data)
    write(MAGIC)
    for a in archives:
        need(type(a.start_ms) is int and type(a.end_ms) is int and
             0 < a.start_ms < a.end_ms < 2**64 and a.start_ms >= previous_end,
             'archive chronology/overlap')
        need(hashlib.sha256(a.raw).hexdigest() == a.sha256, 'raw digest mismatch')
        if previous_end and a.start_ms > previous_end:
            missing_windows.append((previous_end,a.start_ms))
        first = count
        for t in decode(provider,a.raw,symbol=symbol,**a.options):
            need(t.raw_sha256 == a.sha256 and t.sequence == count-first and
                 a.start_ms <= t.timestamp_ms < a.end_ms and t.timestamp_ms >= previous_ms and
                 not t.sampled and math.isfinite(t.bid) and math.isfinite(t.ask) and 0 < t.bid <= t.ask,
                 'tick provenance/coverage')
            if feed is None:feed=t.source
            need(t.source == feed and count < 2**64-1, 'feed or sequence overflow')
            count+=1
            write(RECORD.pack(count,t.timestamp_ms,t.bid,t.ask))
            previous_ms=t.timestamp_ms
        need(count>first,'empty archive; explicit coverage hold')
        archive_receipts.append(dict(sha256=a.sha256,start_ms=a.start_ms,end_ms=a.end_ms,
                                     first_sequence=first+1,last_sequence=count))
        previous_end=a.end_ms
    need(count>0,'empty stream')
    return dict(schema='TBQSEQ01',provider=provider,source=feed,symbol=symbol,count=count,
                stream_sha256=digest.hexdigest(),archives=archive_receipts,
                missing_windows=missing_windows,execution_qualified=False)


def records(source):
    """Read sequential records with structural validation, not authentication."""
    need(source.read(len(MAGIC)) == MAGIC,'quote stream magic')
    seq=last=0
    while True:
        raw=source.read(RECORD.size)
        if not raw:break
        need(len(raw)==RECORD.size,'truncated quote record')
        i,t,b,a=RECORD.unpack(raw)
        need(i==seq+1 and t>0 and t>=last and math.isfinite(b) and math.isfinite(a) and 0<b<=a,'quote stream order/price')
        seq,last=i,t
        yield i,t,b,a
    need(seq>0,'empty stream')
