"""Attended MT5 investor-demo capture. No trade API calls or credentials on disk."""
import argparse
import getpass
import hashlib
import json
import math
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

START, END = 1795780800000, 1795781400000
BROKERS = {'dukascopy': 'dukascopy_mt5_demo', 'pepperstone': 'pepperstone_mt5_demo'}
METALS = {'XAUUSD': 'XAU', 'XAGUSD': 'XAG'}
FIELDS = ('time', 'bid', 'ask', 'last', 'volume', 'time_msc', 'flags', 'volume_real')
SPEC = ('name', 'currency_base', 'currency_profit', 'currency_margin', 'digits', 'trade_contract_size', 'trade_tick_size', 'volume_min', 'volume_max', 'volume_step', 'swap_mode', 'swap_long', 'swap_short', 'trade_calc_mode')
ACCOUNT = ('currency', 'leverage', 'margin_so_mode', 'margin_so_call', 'margin_so_so')
MAX_ROWS = 500000


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('ascii')


def sha(raw): return hashlib.sha256(raw).hexdigest()


def publish(path, raw):
    with path.open('xb') as f:
        f.write(raw); f.flush(); os.fsync(f.fileno())


def verify(api, broker, login, server):
    a, t = api.account_info(), api.terminal_info()
    if (a is None or t is None or t.connected is not True or a.login != login or a.server != server
            or broker not in a.company.lower() or a.trade_mode != api.ACCOUNT_TRADE_MODE_DEMO
            or a.trade_allowed is not False):
        raise ValueError('connected investor-only demo identity required')
    return {k: getattr(a, k) for k in ACCOUNT}


def spec(api, name, metal):
    s = api.symbol_info(name)
    if s is None or s.name != name or s.custom is not False or s.currency_base != METALS[metal] or s.currency_profit != 'USD':
        raise ValueError('exact non-custom USD metals instrument required')
    return {k: getattr(s, k) for k in SPEC}


def rows(ticks):
    if ticks is None or not 0 < len(ticks) <= MAX_ROWS:
        raise ValueError('missing, empty or oversized terminal response')
    result = []; prev = START
    for tick in ticks:
        sec, b, a, last, vol, ms, flags, real = (tick[k] for k in FIELDS)
        sec, vol, ms, flags = map(int, (sec, vol, ms, flags))
        b, a, last, real = map(float, (b, a, last, real))
        if (not prev <= ms < END+1000 or sec != ms//1000 or min(vol, flags) < 0
                or not all(math.isfinite(x) and x >= 0 for x in (b, a, last, real))):
            raise ValueError('invalid native tick')
        # Preserve the returned boundary second too; importer applies half-open interval.
        result.append([sec, repr(b), repr(a), repr(last), vol, ms, flags, repr(real)])
        prev = ms
    if not any(r[5] < END for r in result): raise ValueError('empty in-window response')
    return result


def capture(api, broker, login, server, password, terminal, names, out):
    if broker not in BROKERS or set(names) != set(METALS) or len(set(names.values())) != 2:
        raise ValueError('two exact metals names required')
    if not password or login <= 0 or not server or not terminal: raise ValueError('missing login configuration')
    try:
        if not api.initialize(str(terminal), login=login, server=server, password=password, timeout=60000):
            raise RuntimeError('MT5 initialization failed')
        account = verify(api, broker, login, server)
        dataset = 'mt5_'+uuid.uuid4().hex
        manifest = dict(kind='R105_MT5_MANIFEST1', venue=BROKERS[broker], dataset=dataset, server=server,
                        account_terms=account, start_ms=START, end_ms=END, pages={}, market_coverage_verified=False)
        out.mkdir(mode=0o700, parents=False, exist_ok=False)
        for metal, name in names.items():
            verify(api, broker, login, server)
            if not api.symbol_select(name, True): raise ValueError('symbol selection failed')
            before = spec(api, name, metal)
            ticks = api.copy_ticks_range(name, datetime.fromtimestamp(START//1000, timezone.utc), datetime.fromtimestamp(END//1000, timezone.utc), api.COPY_TICKS_ALL)
            native = rows(ticks)
            if verify(api, broker, login, server) != account or spec(api, name, metal) != before:
                raise ValueError('account terms or instrument changed during sample')
            raw = canonical(dict(kind='R105_MT5_PAGE1', venue=BROKERS[broker], dataset=dataset,
                                 symbol=metal, spec=before, start_ms=START, end_ms=END, rows=native))
            publish(out/(metal+'.json'), raw)
            manifest['pages'][metal] = dict(sha256=sha(raw), returned=len(native), in_window=sum(r[5]<END for r in native))
        raw = canonical(manifest); publish(out/'manifest.json', raw)
        return {'decision':'MT5_TERMINAL_SAMPLE_PASS', 'manifest_sha256':sha(raw), 'pages':manifest['pages'], 'orders_sent':0}
    finally:
        api.shutdown()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--broker', choices=BROKERS, required=True); p.add_argument('--terminal', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True); p.add_argument('--gold', default='XAUUSD'); p.add_argument('--silver', default='XAGUSD')
    a=p.parse_args()
    if os.name != 'nt': p.error('run on Windows with the official MT5 terminal and Python package')
    if not a.terminal.is_file() or a.output.exists() or not a.output.parent.is_dir(): p.error('explicit terminal executable and new private output directory required')
    try:
        import MetaTrader5 as api
        login=int(input('MT5 demo account number: ')); server=input('Exact MT5 demo server: ').strip()
        password=getpass.getpass('Investor password (read-only): ')
        result=capture(api,a.broker,login,server,password,a.terminal,{'XAUUSD':a.gold,'XAGUSD':a.silver},a.output)
        print(json.dumps(result, indent=2)); return 0
    except Exception:
        print('MT5_CAPTURE_HOLD; inspect terminal privately'); return 2


if __name__ == '__main__': raise SystemExit(main())
