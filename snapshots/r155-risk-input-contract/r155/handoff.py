"""Offline risk input contract. No sizing, order construction, transport or authority."""
import hashlib
import json

I64 = 2**63-1
SYMBOLS = {'EUR/USD', 'GBP/USD', 'USD/JPY'}


def digest(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('ascii')).hexdigest()


def integer(x, lo=0, hi=I64):
    if type(x) is not int or not lo <= x <= hi:
        raise ValueError('INTEGER_CONTRACT')
    return x


def require(ok, why):
    if not ok:
        raise ValueError(why)


def prepare(s, d, *, now, cap, unresolved, quote_age=2000, account_age=5000):
    """Produce digest-bound observed input, never a reconciled native View.

    All values use existing R149/R152 fixed-point units. Explicit zero exposure
    for the candidate is mandatory; no protection evidence is qualified here.
    Called offline on a captured snapshot, not from an SDK or quote callback.
    """
    out = dict(kind='R155_RISK_HANDOFF1', input_ready=False, risk_input=None,
               inventory_complete=False, execution_enabled=False, admission='HOLD')
    try:
        require(s['kind']=='R152_OBSERVED_SNAPSHOT1' and s['execution_enabled'] is False
                and s['inventory_complete'] is False and s['instrument_status_verified'] is False
                and d['execution_enabled'] is False, 'OBSERVATION_BOUNDARY')
        now=integer(now); cap=integer(cap,1); unresolved=integer(unresolved)
        quote_age=integer(quote_age,1,10000); account_age=integer(account_age,1,60000)
        require(unresolved==0,'UNRESOLVED_COMMANDS')
        fe=integer(s['feed_epoch'],1); te=integer(s['trade_epoch'],1)
        fs=integer(s['feed_sequence'],1); ts=integer(s['trade_sequence'],1)
        seen=integer(s['observed_ms']); captured=integer(s['captured_ms'])
        require(seen<=captured<=now,'SNAPSHOT_CLOCK')
        symbol=d['symbol']; require(symbol in SYMBOLS,'UNSUPPORTED_SYMBOL')
        b=s['books'][symbol]; seq=integer(b['sequence'],1); receipt=integer(b['receipt'])
        bid=integer(b['bid'],1); ask=integer(b['ask'],bid); at=integer(b['at'])
        require(integer(b['epoch'],1)==integer(d['epoch'],1)==fe and seq==integer(d['sequence'],1)<=fs
                and receipt==integer(d['receipt_ms'])<=seen and at==integer(d['quote_ms'])
                and bid==integer(d['bid'],1) and ask==integer(d['ask'],1),'QUOTE_BINDING')
        require(0<=now-receipt<=quote_age,'QUOTE_STALE')
        signal=integer(d['signal_ms']); decision=integer(d['decision_ms'])
        require(receipt<=decision<=captured and signal<=at<=signal+60000,'DECISION_CLOCK')
        st=s['instrument_status'][symbol]
        require(st['status']=='1' and integer(st['epoch'],1)==fe and integer(st['sequence'],1)<seq
                and integer(st['receipt'])<=receipt,'STATUS_BINDING')
        a=s['account']; require(a is not None and a['currency']=='USD','USD_ACCOUNT_UNKNOWN')
        require(0<=now-integer(a['receipt'])<=account_age and a['receipt']<=seen,'ACCOUNT_STALE')
        equity=integer(a['equity'],1); margin=integer(a['margin']); leverage=integer(a['leverage'],1)
        exposures=s['exposures']; orders=s['orders']
        require(len(exposures)<=10000 and len(orders)<=10000,'CAPACITY')
        require(symbol in exposures,'SYMBOL_EXPOSURE_UNKNOWN')
        for k,e in exposures.items():
            require(k in SYMBOLS,'UNSUPPORTED_EXPOSURE')
            require(0<=now-integer(e['receipt'])<=account_age and e['receipt']<=seen,'EXPOSURE_STALE')
            require(integer(e['amount'],-I64)==0,'NONZERO_EXPOSURE_UNQUALIFIED')
            integer(e['price'])
        for o in orders.values():
            require(o['state'] in ('FILLED','CANCELED','REJECTED') and integer(o['leaves'])==0,'ACTIVE_OR_UNKNOWN_ORDER')
            require(integer(o['receipt'])<=seen,'ORDER_CLOCK')
        p=d['plan']; require(d['reason']=='SHADOW_PLAN' and p['execution_enabled'] is False
                and integer(p['signal_ms'])==signal and integer(p['quote_ms'])==at,'PLAN_BINDING')
        sleeve=p['sleeve']; require(sleeve in ('LONG_A','LONG_B','SHORT_A','SHORT_B'),'SLEEVE')
        factor=integer(p['factor_bp']); require(factor in (5000,10000),'MODEL_FACTOR')
        stop=integer(p['stop'],1); target=integer(p['target'],1)
        require((stop<bid and target>ask) if sleeve.startswith('LONG') else (stop>ask and target<bid),'GEOMETRY')
        out.update(input_ready=True, risk_input=dict(feed_epoch=fe,trade_epoch=te,feed_sequence=fs,
            trade_sequence=ts,symbol=symbol,sequence=seq,bid=bid,ask=ask,receipt_ms=receipt,
            quote_ms=at,signal_ms=signal,now_ms=now,equity=equity,margin=margin,leverage=leverage,
            account_receipt=a['receipt'],sleeve=sleeve,stop=stop,target=target,factor_bp=factor,
            cap=cap,unresolved=unresolved,quote_age=quote_age,account_age=account_age,
            snapshot_sha256=digest(s),decision_sha256=digest(d)),reason='OFFLINE_INPUT_ONLY')
        out['input_sha256']=digest(out['risk_input'])
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError) as e:
        out.update(input_ready=False,risk_input=None,reason=str(e) if isinstance(e,ValueError) else 'MALFORMED_INPUT')
    return out
