#!/usr/bin/env python3
"""One-shot, operator-owned R180 -> OpenAlice status export; never calls trade routes."""
import argparse
import json
import math
import os
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

MAX_BODY = 16384
MODEL = 'gpt-6-sol'

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())

def validate(s):
    if not isinstance(s, dict) or s.get('mode') not in ('FIXTURE', 'UNQUALIFIED'):
        raise ValueError('MODE')
    for key in ('disabled', 'position', 'fixtureSession', 'brokerConnected', 'ordersEnabled'):
        if type(s.get(key)) is not bool:
            raise ValueError('STATUS_SCHEMA')
    if s['ordersEnabled'] or s['brokerConnected']:
        raise ValueError('UNEXPECTED_EXECUTION_STATE')
    if s['mode'] == 'UNQUALIFIED' and (not s['disabled'] or s['fixtureSession'] or s['position']):
        raise ValueError('UNQUALIFIED_STATE')
    if type(s.get('pending')) is not int or not 0 <= s['pending'] <= 64:
        raise ValueError('PENDING')
    equity = s.get('virtualEquity')
    if type(equity) not in (int, float) or not math.isfinite(equity):
        raise ValueError('VIRTUAL_EQUITY')
    if s.get('model') != MODEL:
        raise ValueError('MODEL')
    return {k: s[k] for k in ('mode', 'disabled', 'position', 'fixtureSession', 'pending', 'virtualEquity', 'model')}

def export(token, port=17901):
    if not isinstance(token, str) or len(token) < 32 or not token.isascii() or any(c.isspace() for c in token):
        raise ValueError('TOKEN_REQUIRED')
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError('PORT')
    req = urllib.request.Request(f'http://127.0.0.1:{port}/status', headers={'Authorization': 'Bearer ' + token, 'Accept': 'application/json'}, method='GET')
    with OPENER.open(req, timeout=3) as response:
        if response.status != 200 or response.headers.get_content_type() != 'application/json':
            raise ValueError('HTTP_RESPONSE')
        raw = response.read(MAX_BODY + 1)
    if len(raw) > MAX_BODY:
        raise ValueError('BODY_LIMIT')
    state = validate(json.loads(raw))
    now = int(time.time())
    return {'schema': 'R182_ALICE_STATUS_V1', 'status': 'OFFLINE_STATUS_ONLY', 'observed_at': now,
            'expires_at': now + 30, 'source': 'R180_LOOPBACK', 'broker_verified': False,
            'orders_authorized': False, 'state': state}

def publish(path, report):
    path = Path(path)
    fd, temp = tempfile.mkstemp(prefix='.r182-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as f:
            json.dump(report, f, allow_nan=False, sort_keys=True, indent=2)
            f.write('\n'); f.flush(); os.fsync(f.fileno())
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--port', type=int, default=17901)
    a = p.parse_args()
    try:
        report = export(os.environ.get('R179_INTERNAL_TOKEN'), a.port)
        code = 0
    except (OSError, ValueError, TypeError, OverflowError):
        now = int(time.time())
        report = {'schema': 'R182_ALICE_STATUS_V1', 'status': 'HOLD', 'observed_at': now,
                  'expires_at': now, 'broker_verified': False, 'orders_authorized': False}
        code = 2
    publish(a.output, report)
    print(report['status'])
    return code

if __name__ == '__main__':
    raise SystemExit(main())
