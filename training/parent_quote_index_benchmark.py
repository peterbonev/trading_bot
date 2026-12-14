"""Synthetic offline parent-index benchmark; no market acquisition or admission."""
import argparse
import hashlib
import json
from pathlib import Path
import resource
import sys
import tempfile
import time
from parent_quote_index import ParentIndex, QUOTE


def run(n, segment_size, probes):
    if not (0 < segment_size <= n <= 10_000_000 and 0 < probes <= 1000):
        raise ValueError('benchmark bounds')
    with tempfile.TemporaryDirectory() as d:
        p, e = Path(d)/'parent.tbq', Path(d)/'side.jsonl'
        h, g = hashlib.sha256(b'TBQSEQ01'), hashlib.sha256()
        base = 1_700_000_000_000
        with p.open('wb') as a, e.open('wb') as b:
            a.write(b'TBQSEQ01')
            for i in range(1, n+1):
                t = base+i
                raw = QUOTE.pack(i,t,2000.0,2000.25)
                line = json.dumps(dict(sequence=i, event_ms=t, update_id=i,
                                       transaction_ms=t, bid='2000', ask='2000.25',
                                       bid_qty='2', ask_qty='3'),
                                  separators=(',', ':')).encode()+b'\n'
                a.write(raw); b.write(line); h.update(raw); g.update(line)
        source_bytes = p.stat().st_size + e.stat().st_size
        baseline = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        t0 = time.perf_counter()
        with ParentIndex(p,e,n,h.hexdigest(),g.hexdigest()) as index:
            scan = time.perf_counter()-t0
            indexed_peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            t1 = time.perf_counter()
            checked = 0
            for k in range(probes):
                offset = (n-segment_size)*k//max(1,probes-1)
                segment = b'TBQSEQ01'+b''.join(QUOTE.pack(j,base+offset+j,2000.0,2000.25)
                                              for j in range(1,segment_size+1))
                count = 0
                for j,t,b,a,prices in index.segment_rows(segment,offset,segment_size):
                    if (j,t,b,a)!=(count+1,base+offset+count+1,2000.0,2000.25) or tuple(map(str,prices))!=('2000','2000.25','2','3'):
                        raise ValueError('segment mismatch')
                    count+=1
                if count!=segment_size:
                    raise ValueError('segment count')
                checked+=count
            elapsed = time.perf_counter()-t1
        return dict(schema='TBPARENTINDEXBENCH01', synthetic=True, rows=n,
                    source_bytes=source_bytes, logical_index_bytes=source_bytes-8+8*n,
                    scan_seconds=scan, scan_rows_per_second=n/scan,
                    baseline_peak_rss_kib=baseline, scan_peak_rss_kib=indexed_peak,
                    final_peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                    checked_segment_rows=checked, segment_seconds=elapsed,
                    segment_rows_per_second=checked/elapsed, segment_size=segment_size,
                    probes=probes, production_qualified=False)


if __name__ == '__main__':
    if not sys.platform.startswith('linux'):
        raise SystemExit('Linux RSS units required')
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rows',type=int,required=True)
    p.add_argument('--segment-size',type=int,default=1024)
    p.add_argument('--probes',type=int,default=32)
    a=p.parse_args()
    print(json.dumps(run(a.rows,a.segment_size,a.probes),sort_keys=True))
