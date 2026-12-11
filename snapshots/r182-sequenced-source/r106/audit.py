"""R106 diagnostic audit of R105 paired snapshots; not trading admission."""
import argparse
import json
from pathlib import Path
from r93.tick_store import Store, Stream, Page, identifier, canonical
from r105.mt5_capture import BROKERS, METALS, START, END, sha
from r105.import_mt5 import decode

BID, ASK = 2, 4
KNOWN_FLAGS = 2 | 4 | 8 | 16 | 32 | 64


def freshness(native, bid, ask, max_age):
    if type(max_age) is not int or max_age < 0:
        raise ValueError('invalid side freshness threshold')
    counters = dict(snapshots=0, bid_updates=0, ask_updates=0, trade_only=0,
                    unknown_age=0, stale=0, fresh_quote_events=0, same_ms=0)
    previous = None
    times = [None, None]
    flags = [row[6] for row in native if row[5] < END]
    for flag, b, a in zip(flags, bid, ask, strict=True):
        t, bp, _ = b
        if a[0] != t or type(flag) is not int or flag <= 0 or flag & ~KNOWN_FLAGS:
            raise ValueError('unknown flags or broken pair')
        if previous is not None:
            counters['same_ms'] += t == previous[0]
            for i, mask in enumerate((BID, ASK)):
                if (bp, a[1])[i] != previous[i+1] and not flag & mask:
                    raise ValueError('price changed without corresponding flag')
        previous = (t, bp, a[1])
        counters['snapshots'] += 1
        for i, (mask, key) in enumerate(((BID, 'bid_updates'), (ASK, 'ask_updates'))):
            if flag & mask:
                times[i] = t
                counters[key] += 1
        if not flag & (BID | ASK):
            counters['trade_only'] += 1
        if None in times:
            counters['unknown_age'] += 1
        elif t - min(times) > max_age:
            counters['stale'] += 1
        elif flag & (BID | ASK):
            counters['fresh_quote_events'] += 1
    return counters


def audit(root, venue, dataset, expected, max_age=1000):
    if venue not in BROKERS.values(): raise ValueError('unsupported MT5 venue')
    identifier(dataset)
    results = {}
    for symbol in METALS:
        base = root / venue / symbol / dataset
        stem = f'{START}-{END}'
        raw_manifest = (base/'manifest.json').read_bytes()
        if sha(raw_manifest) != expected: raise ValueError('manifest digest mismatch')
        m = json.loads(raw_manifest)
        if (m['kind'],m['venue'],m['dataset'],m['start_ms'],m['end_ms'],m['market_coverage_verified']) != ('R105_MT5_MANIFEST1',venue,dataset,START,END,False) or set(m['pages']) != set(METALS):
            raise ValueError('manifest identity mismatch')
        raw = (base/'raw'/f'{stem}.json').read_bytes()
        meta = m['pages'][symbol]
        if sha(raw) != meta['sha256']: raise ValueError('native source digest mismatch')
        page = json.loads(raw)
        scale,bid,ask = decode(page,m,symbol)
        if len(page['rows']) != meta['returned'] or len(bid) != meta['in_window']:
            raise ValueError('native count mismatch')
        receipt = dict(kind='R105_MT5_PAIR1',venue=venue,symbol=symbol,dataset=dataset,start=START,end=END,
                       source_sha256=sha(raw),manifest_sha256=expected,paired_snapshots=len(bid),market_coverage_verified=False)
        if (base/'receipts'/f'{stem}.json').read_bytes() != canonical(receipt):
            raise ValueError('pair receipt mismatch')
        for side, values in (('bid',bid),('ask',ask)):
            stream = Stream(venue,symbol,side,dataset,scale,1)
            if (base/side/'stream.json').read_bytes() != canonical(stream.identity()):
                raise ValueError('stream identity mismatch')
            store = Store(root,stream)
            if store.read(START,END) != Page(values,False,sha(raw)):
                raise ValueError('binary page differs from native source')
            if tuple(store.replay(START,END,END-START)) != values:
                raise ValueError('binary replay differs from native source')
        result = freshness(page['rows'],bid,ask,max_age)
        spreads = [a[1]-b[1] for b,a in zip(bid,ask,strict=True)]
        results[symbol] = dict(**result, price_scale=scale, min_spread_units=min(spreads),max_spread_units=max(spreads))
    return dict(kind='R106_MT5_AUDIT1',venue=venue,dataset=dataset,manifest_sha256=expected,max_age_ms=max_age,
                decision='STORAGE_DIAGNOSTIC_PASS',strategy_admission='HOLD',market_coverage_verified=False,symbols=results)


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,required=True);p.add_argument('--venue',required=True);p.add_argument('--dataset',required=True)
    p.add_argument('--manifest-sha',required=True);p.add_argument('--max-age-ms',type=int,default=1000)
    a=p.parse_args();print(json.dumps(audit(a.root,a.venue,a.dataset,a.manifest_sha,a.max_age_ms),indent=2))
