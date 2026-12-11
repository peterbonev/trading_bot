#!/usr/bin/env python3
"""One-shot local workspace report reader. No network, credentials or trading authority."""
import argparse
import json
import math
import os
import stat
import time
from pathlib import Path

MAX_BODY = 16384
MODEL = 'gpt-6-sol'
BASE = {'schema', 'status', 'observed_at', 'expires_at', 'broker_verified', 'orders_authorized'}
STATE = {'mode', 'disabled', 'position', 'fixtureSession', 'pending', 'virtualEquity', 'model'}

def unique(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError('DUPLICATE_KEY')
        out[key] = value
    return out

def inspect(report, now):
    if type(now) is not int or now < 0 or not isinstance(report, dict):
        raise ValueError('REPORT_SCHEMA')
    if report.get('schema') != 'R182_ALICE_STATUS_V1' or report.get('broker_verified') is not False or report.get('orders_authorized') is not False:
        raise ValueError('AUTHORITY_DENIED')
    at, expires = report.get('observed_at'), report.get('expires_at')
    if type(at) is not int or type(expires) is not int or not 0 <= at <= now:
        raise ValueError('TIME_SCHEMA')
    base = {'broker_verified': False, 'orders_authorized': False}
    if report.get('status') == 'HOLD':
        if set(report) != BASE or expires != at:
            raise ValueError('HOLD_SCHEMA')
        return {**base, 'classification': 'HOLD'}
    if report.get('status') != 'OFFLINE_STATUS_ONLY' or set(report) != BASE | {'source', 'state'} or report.get('source') != 'R180_LOOPBACK' or expires != at + 30:
        raise ValueError('STATUS_SCHEMA')
    s = report['state']
    if not isinstance(s, dict) or set(s) != STATE or s['mode'] not in ('UNQUALIFIED', 'FIXTURE') or s['model'] != MODEL:
        raise ValueError('STATE_SCHEMA')
    if any(type(s[k]) is not bool for k in ('disabled', 'position', 'fixtureSession')) or type(s['pending']) is not int or not 0 <= s['pending'] <= 64:
        raise ValueError('STATE_SCHEMA')
    eq = s['virtualEquity']
    if type(eq) not in (int, float) or not math.isfinite(eq):
        raise ValueError('VIRTUAL_EQUITY')
    if s['mode'] == 'UNQUALIFIED' and (not s['disabled'] or s['position'] or s['fixtureSession'] or s['pending']):
        raise ValueError('UNQUALIFIED_STATE')
    if now >= expires:
        return {**base, 'classification': 'STALE'}
    if s['mode'] == 'UNQUALIFIED':
        label = 'DISABLED_UNQUALIFIED'
    elif s['disabled']:
        label = 'FIXTURE_DISABLED'
    elif s['position']:
        label = 'FIXTURE_POSITION'
    elif s['pending']:
        label = 'FIXTURE_PENDING'
    else:
        label = 'FIXTURE_IDLE'
    return {**base, 'classification': label, 'observed_at': at, 'expires_at': expires,
            'simulated_equity': eq, 'virtual_position_present': s['position'], 'pending': s['pending']}

def read(path, now=None):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as f:
        st = os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_size > MAX_BODY:
            raise ValueError('FILE_SCHEMA')
        raw = f.read(MAX_BODY + 1)
    if len(raw) > MAX_BODY:
        raise ValueError('BODY_LIMIT')
    return inspect(json.loads(raw, object_pairs_hook=unique), int(time.time()) if now is None else now)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('report', type=Path)
    a = p.parse_args()
    try:
        out = read(a.report)
    except (OSError, ValueError, TypeError, OverflowError):
        out = {'classification': 'HOLD', 'broker_verified': False, 'orders_authorized': False}
    print(json.dumps(out, allow_nan=False, sort_keys=True))
    return 2 if out['classification'] in ('HOLD', 'STALE') else 0

if __name__ == '__main__':
    raise SystemExit(main())
