"""Read-only MT5 bulk capture into R108; UTC review and account binding required."""
import argparse
import getpass
import hmac
import json
import math
import operator
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from r105.mt5_capture import BROKERS, FIELDS, MAX_ROWS, verify, spec
from r108.coverage import plan, windows, collect, publish, canonical, sha


def normalize(ticks, a, b):
    if ticks is None or len(ticks) >= MAX_ROWS:
        raise ValueError('missing or potentially capped response')
    result = []; prev = a
    for tick in ticks:
        sec, bid, ask, last, vol, ms, flags, real = (tick[k] for k in FIELDS)
        sec, vol, ms, flags = map(operator.index, (sec, vol, ms, flags))
        bid, ask, last, real = map(float, (bid, ask, last, real))
        if not prev <= ms < b+1000 or sec != ms//1000 or min(vol, flags)<0 or not all(math.isfinite(x) and x>=0 for x in (bid,ask,last,real)):
            raise ValueError('invalid native response')
        prev = ms
        if ms < b:
            result.append([sec,repr(bid),repr(ask),repr(last),vol,ms,flags,repr(real)])
    return result


def clock_review(raw, pin, p, server, name):
    if sha(raw)!=pin: raise ValueError('clock review digest mismatch')
    r=json.loads(raw)
    if (r['kind'],r['plan_sha256'],r['server'],r['native_symbol'],r['time_basis']) != ('R109_CLOCK_REVIEW1',sha(canonical(p)),server,name,'UTC_VERIFIED') or not isinstance(r.get('evidence'),str) or not r['evidence'].strip():
        raise ValueError('UTC time basis not reviewed for this plan')


def capture(api, root, p, broker, login, server, password, terminal, name, key, review, pin):
    list(windows(p))
    if BROKERS.get(broker)!=p['venue'] or type(login) is not int or login<=0 or not server or not password or not terminal or not name or len(key)!=32 or p['end_ms']>time.time_ns()//1000000:
        raise ValueError('invalid demo acquisition configuration')
    clock_review(review,pin,p,server,name)
    try:
        if not api.initialize(str(terminal),login=login,server=server,password=password,timeout=60000):
            raise RuntimeError('MT5 initialization failed')
        account=verify(api,broker,login,server)
        if not api.symbol_select(name,True):raise ValueError('symbol selection failed')
        instrument=spec(api,name,p['symbol'])
        identity=dict(plan_sha256=sha(canonical(p)),login=login,server=server,broker=broker)
        tag=hmac.digest(key,canonical(identity),'sha256').hex()
        binding=canonical(dict(kind='R109_BINDING1',account_tag=tag,plan_sha256=identity['plan_sha256'],server=server,account_terms=account,instrument=instrument,clock_review_sha256=pin))
        if not (root/'binding.json').exists() and root.exists() and any(root.iterdir()):
            raise ValueError('unbound existing ledger cannot be adopted')
        publish(root/'binding.json',binding)
        def check():
            if verify(api,broker,login,server)!=account or spec(api,name,p['symbol'])!=instrument:
                raise ValueError('account terms or instrument changed')
        def fetch(a,b):
            check()
            ticks=api.copy_ticks_range(name,datetime.fromtimestamp(a//1000,timezone.utc),datetime.fromtimestamp(b//1000,timezone.utc),api.COPY_TICKS_ALL)
            status=api.last_error()
            if ticks is None or not status or status[0]!=1:
                raise RuntimeError('terminal request failed')
            rows=normalize(ticks,a,b)
            check()
            return rows
        check()
        stats=collect(root,p,fetch)
        check()
        return dict(kind='R109_CAPTURE_DIAGNOSTIC1',plan_sha256=identity['plan_sha256'],binding_sha256=sha(binding),stats=stats,market_coverage_verified=False,strategy_admission='HOLD',orders_sent=0)
    finally:
        api.shutdown()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--broker',choices=BROKERS,required=True);parser.add_argument('--symbol',choices=('XAUUSD','XAGUSD'),required=True)
    parser.add_argument('--native-symbol',required=True);parser.add_argument('--dataset',required=True)
    for arg in ('terminal','root','key-file','clock-review'):parser.add_argument('--'+arg,type=Path,required=True)
    parser.add_argument('--clock-sha',required=True)
    args=parser.parse_args()
    if os.name!='nt':parser.error('official MT5 Windows terminal required')
    if not args.terminal.is_file() or not args.root.parent.is_dir():parser.error('explicit terminal and existing private parent required')
    try:
        import MetaTrader5 as api
        key=args.key_file.read_bytes();review=args.clock_review.read_bytes()
        login=int(input('MT5 demo account number: '));server=input('Exact MT5 server: ').strip();password=getpass.getpass('Investor password: ')
        p=plan(BROKERS[args.broker],args.symbol,args.dataset)
        print(json.dumps(capture(api,args.root,p,args.broker,login,server,password,args.terminal,args.native_symbol,key,review,args.clock_sha),indent=2));return 0
    except Exception:
        print('MT5_BULK_HOLD; inspect private terminal and review evidence');return 2


if __name__=='__main__':raise SystemExit(main())
