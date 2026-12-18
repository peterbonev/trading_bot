"""7g: bounded acquisition of missing tick archives; offline by default."""
import argparse
import json
import time
from pathlib import Path
from urllib.error import URLError
from provider_archive_inventory import SCOPES, expected, scan, load, need
from provider_readiness import FIELDS, PATHS, write
from archive_receipt_review import canonical, sha

DIRECT = {'dukascopy', 'histdata'}


def queue(inv, planner):
    p, s = inv['provider'], inv['symbol']
    need(inv['schema'] == 'TBARCHIVEINVENTORY01' and (p, s) in SCOPES,
         'inventory scope')
    need(inv['source_authenticated'] is False and inv['training_qualified'] is False,
         'inventory authority')
    rows = inv['rows']
    need(type(rows) is list and len(rows) == inv['expected'] and bool(rows),
         'inventory rows')
    seen = set()
    jobs = []
    blocked = bool(inv['errors'])
    for row in rows:
        params = row['parameters']
        need(set(params) == {'start','end','kind','interval','hour','week'} and
             params['kind'] == 'tick' and params['interval'] == 'M1',
             'request parameters')
        req = planner(p, s, **params)
        need(req == row['request'] and req not in seen, 'request mismatch/duplicate')
        seen.add(req)
        state = row['status']
        need(state in ('PRESENT','MISSING','CONFLICT','IMPORT_REVIEW_HOLD'),
             'inventory state')
        if state in ('CONFLICT','IMPORT_REVIEW_HOLD'):
            blocked = True
        if state == 'MISSING':
            jobs.append(dict(request=req, parameters=params))
    return dict(provider=p, symbol=s, inventory_sha256=sha(canonical(inv)),
                status='MANUAL_HOLD' if blocked else
                       'AUTHORIZED_IMPORT_ONLY' if p not in DIRECT else
                       'MISSING_REQUESTS' if jobs else 'NO_MISSING_REQUESTS',
                jobs=jobs, training_qualified=False)


def batch(plan, root, *, acquire, store, limit, delay, execute=False, sleep=time.sleep):
    need(type(limit) is int and 1 <= limit <= 50 and
         type(delay) is int and delay >= 2, 'bounded batch policy')
    p, s = plan['provider'], plan['symbol']
    need((p, s) in SCOPES, 'batch scope')
    selected = plan['jobs'][:limit] if (p in DIRECT and
                 plan['status'] == 'MISSING_REQUESTS') else []
    results = []
    if execute:
        for i, job in enumerate(selected):
            if i:
                sleep(delay)
            try:
                url, raw = acquire(p, s, **job['parameters'])
                need(url == job['request'] and bool(raw), 'acquisition mismatch')
                receipt = store(root, p, s, raw, url, job['parameters'])
                results.append(dict(request=url, status='RAW_STORED_UNQUALIFIED',
                                    receipt=receipt))
            except (OSError, URLError, ValueError, TypeError, KeyError) as e:
                results.append(dict(request=job['request'], status='ERROR_HOLD',
                                    error=type(e).__name__ + ': ' + str(e)[:250]))
                break
    return dict(schema='TBACQUISITIONBATCH01', provider=p, symbol=s,
                inventory_sha256=plan['inventory_sha256'], queue_status=plan['status'],
                mode='EXECUTE' if execute else 'DRY_RUN', missing=len(plan['jobs']),
                selected=selected, results=results, status='READINESS_RECHECK_REQUIRED',
                source_authenticated=False, training_qualified=False,
                economic_qualified=False, production_qualified=False)


def run(config_path, root, output, provider, symbol, *, planner, registry,
        acquire, store, limit, delay, execute=False):
    config_path, output = Path(config_path), Path(output)
    config = json.loads(load(config_path))
    need(type(config) is dict and set(config) == {'cases'} and
         type(config['cases']) is list, 'campaign schema')
    cases = {}
    for c in config['cases']:
        need(type(c) is dict and set(c) == FIELDS, 'case schema')
        key = (c['provider'], c['symbol'])
        need(key in SCOPES and key not in cases, 'case scope')
        cases[key] = c
    need((provider, symbol) in cases, 'configured scope required')
    c = dict(cases[provider, symbol])
    for k in PATHS:
        need(type(c[k]) is str and c[k].strip(), 'input path')
        c[k] = config_path.parent / c[k]
    profile = json.loads(load(c['profile']))
    cal = json.loads(load(c['calendar']))
    need(sha(canonical(profile)) == c['profile_sha256'] and
         sha(canonical(cal)) == c['calendar_sha256'] and
         sha(load(c['profile_evidence'])) == profile['evidence_sha256'] and
         sha(load(c['calendar_evidence'])) == c['calendar_evidence_sha256'],
         'evidence pins')
    units = expected(provider, symbol, cal, c['start'], c['end'], planner)
    inv = scan(root, provider, symbol, units, registry[provider]['lineage'], planner, profile)
    q = queue(inv, planner)
    output.mkdir(exist_ok=False)
    write(output/'inventory-before.json', inv)
    write(output/'queue.json', q)
    result = batch(q, root, acquire=acquire, store=store, limit=limit,
                   delay=delay, execute=execute)
    after = scan(root, provider, symbol, units, registry[provider]['lineage'], planner, profile)
    write(output/'inventory-after.json', after)
    result['after_inventory_sha256'] = sha(canonical(after))
    result['after_counts'] = after['counts']
    write(output/'batch.json', result)
    return result


def main():
    from anonymous_acquisition import plan, REGISTRY, acquire, store
    p = argparse.ArgumentParser(description=__doc__)
    for k in ('config','root','output'):
        p.add_argument('--'+k, type=Path, required=True)
    p.add_argument('--provider', required=True)
    p.add_argument('--symbol', required=True)
    p.add_argument('--limit', type=int, default=1)
    p.add_argument('--delay', type=int, default=5)
    p.add_argument('--execute', action='store_true')
    p.add_argument('--terms-reviewed', action='store_true')
    a = p.parse_args()
    need(not a.execute or a.terms_reviewed, 'review terms and request limits')
    r = run(a.config, a.root, a.output, a.provider, a.symbol, planner=plan,
            registry=REGISTRY, acquire=acquire, store=store, limit=a.limit,
            delay=a.delay, execute=a.execute)
    print(json.dumps(r, indent=2))
    return 2  # raw acquisition never grants qualification


if __name__ == '__main__':
    raise SystemExit(main())
