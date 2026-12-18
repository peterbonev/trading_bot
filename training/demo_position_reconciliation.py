"""Offline demo inventory comparison. Never issues, amends or closes orders."""
import hashlib
import json
import re
from decimal import Decimal


def need(ok,msg):
    if not ok:raise ValueError(msg)


def pin(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def uint(x):return type(x) is int and 0<x<2**64


def price(x):
    need(type(x) is str and len(x)<=64 and re.fullmatch(r'\d+(?:\.\d+)?',x) is not None,'decimal')
    v=Decimal(x);need(v>0,'nonpositive value');return v


def inventory(x):
    need(type(x) is list,'inventory');out={}
    for row in x:
        need(set(row)=={'position_id','symbol','side','quantity','entry','sl','tp'} and
             uint(row['position_id']) and row['position_id'] not in out and
             type(row['symbol']) is str and bool(row['symbol']) and row['side'] in ('LONG','SHORT'), 'position identity')
        # Missing protections are represented explicitly and never silently ignored.
        qty,entry=price(row['quantity']),price(row['entry'])
        sl,tp=(None if row[k] is None else price(row[k]) for k in ('sl','tp'))
        out[row['position_id']]=(row['symbol'],row['side'],qty,entry,sl,tp)
    return out


def compare(expected, observed, trusted, now_ms, max_age_ms):
    need(trusted=={'expected':pin(expected),'observed':pin(observed)},'snapshot pins')
    need(uint(now_ms) and uint(max_age_ms) and max_age_ms<=60000,'freshness policy')
    for x in (expected,observed):
        need(x['schema']=='TBDEMOINVENTORY01' and x['environment']=='demo' and
             type(x['broker']) is str and bool(x['broker']) and type(x['account_alias']) is str and bool(x['account_alias']) and
             x['complete'] is True and uint(x['watermark']) and uint(x['observed_ms']) and
             0<=now_ms-x['observed_ms']<=max_age_ms,'snapshot scope or freshness')
    need(all(expected[k]==observed[k] for k in ('broker','account_alias','watermark')),'snapshot scope or watermark mismatch')
    a,b=inventory(expected['positions']),inventory(observed['positions'])
    missing=sorted(a.keys()-b.keys());unexpected=sorted(b.keys()-a.keys())
    mismatched=sorted(k for k in a.keys()&b.keys() if a[k]!=b[k])
    unprotected=sorted(k for k,v in b.items() if v[4] is None or v[5] is None)
    matched=not (missing or unexpected or mismatched or unprotected)
    return dict(schema='TBDEMOINVENTORY_REVIEW01',pins=trusted,watermark=expected['watermark'],
                missing=missing,unexpected=unexpected,mismatched=mismatched,unprotected=unprotected,
                status='MATCH_DIAGNOSTIC_ONLY' if matched else 'HOLD_MISMATCH',
                inventory_matches=matched,source_authenticated=False,execution_qualified=False,
                order_authorized=False,production_qualified=False)
