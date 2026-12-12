"""Offline provenance-bound reconstruction of one provider/instrument corpus.

No network, no order authority, no inference of authenticity from local hashes.
Input receipts and profile/calendar evidence must be independently reviewed.
"""
import datetime as dt
import hashlib
import json
import tempfile
from anonymous_acquisition import plan, REGISTRY
from anonymous_ticks import UTC, EST, LIMIT, ms, need
from anonymous_stream import Archive, assemble
from anonymous_coverage import audit
from calendar_corpus import Calendar

SYMBOLS={'EURUSD','GBPUSD','XAUUSD','XAGUSD'}
PROVIDERS={'dukascopy','histdata','fxcm'}
BASES={'bid','ask','midpoint'}

def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()

def sha(value):
    return hashlib.sha256(value).hexdigest()

def digest(value):
    return isinstance(value,str) and len(value)==64 and all(c in '0123456789abcdef' for c in value)

def profile_options(profile,provider):
    need(type(profile) is dict and digest(profile.get('evidence_sha256')), 'decoder evidence pin')
    common={'provider','symbol','evidence_sha256'}
    specific={'dukascopy':{'divisor'},'histdata':{'clock'},'fxcm':{'format','offset_minutes','week_convention'}}[provider]
    need(set(profile)==common|specific,'profile schema')
    if provider=='dukascopy':
        need(type(profile['divisor']) is int and profile['divisor']>0,'explicit price divisor')
    elif provider=='histdata':
        need(profile['clock']=='UTC-05:00-fixed','HistData fixed clock')
    else:
        need(profile['week_convention']=='ISO-MONDAY' and type(profile['offset_minutes']) is int and
             -1440<profile['offset_minutes']<1440 and isinstance(profile['format'],str) and
             0<len(profile['format'])<=128,'FXCM verified ISO-week/clock profile')
    return profile

def archive_for(receipt,raw,provider,symbol,profile):
    need(type(receipt) is dict and receipt.get('provider')==provider and receipt.get('symbol')==symbol and
         receipt.get('lineage')==REGISTRY[provider]['lineage'] and type(raw) is bytes and
         0<len(raw)<=LIMIT and receipt.get('bytes')==len(raw) and receipt.get('sha256')==sha(raw) and
         type(receipt.get('retrieved_ns')) is int and receipt['retrieved_ns']>0,'raw receipt identity')
    p=receipt.get('parameters')
    need(type(p) is dict and set(p) in ({'start','end','kind','interval','hour','week'},
                                        {'provider','symbol','start','end','kind','interval','hour','week'}) and
         p.get('provider',provider)==provider and p.get('symbol',symbol)==symbol and p['kind']=='tick' and
         type(p['hour']) is int and type(p['week']) is int,'acquisition unit')
    expected=plan(provider,symbol,p['start'],p['end'],p['kind'],p['interval'],p['hour'],p['week'])
    # Imported copies require a separately qualified receipt path; do not
    # promote a local filename into proof of a provider response.
    need(receipt.get('request')==expected,'provider request mismatch')
    day=dt.date.fromisoformat(p['start'])
    if provider=='dukascopy':
        a=dt.datetime.combine(day,dt.time(p['hour']),UTC); b=a+dt.timedelta(hours=1)
        options=dict(hour_start=a,divisor=profile['divisor'])
    elif provider=='histdata':
        a=dt.datetime.combine(day,dt.time(),EST)
        b=a.replace(year=a.year+(a.month==12),month=a.month%12+1)
        options={}
    else:
        # Only ISO-based archive semantics are supported; evidence must
        # explicitly establish this convention for the actual FXCM archive.
        a=dt.datetime.combine(dt.date.fromisocalendar(day.year,p['week'],1),dt.time(),UTC)
        b=a+dt.timedelta(days=7)
        options=dict(fxcm_format=profile['format'],fxcm_offset_minutes=profile['offset_minutes'])
    return Archive(ms(a),ms(b),receipt['sha256'],raw,options)

def qualify(items,sink,*,provider,symbol,profile,profile_sha256,calendar,calendar_sha256,
            calendar_evidence_sha256,start,end,max_gap_ms,basis,min_calendar_days=120):
    """Reconstruct exact quote bytes and audit entire declared calendar window.

    items: ordered iterator of (raw acquisition receipt, raw bytes, receipt SHA256).
    sink: disposable staging output; publish only after structural PASS.
    Real archive completeness/terms/source identity remain external gates.
    """
    need(provider in PROVIDERS and symbol in SYMBOLS and basis in BASES and
         type(min_calendar_days) is int and min_calendar_days>=1 and
         type(start) is int and type(end) is int and 0<start<end<=((1<<64)-1)//60000 and
         isinstance(calendar,Calendar) and calendar.start<=start<end<=calendar.end and
         digest(calendar_evidence_sha256),'corpus bounds/evidence')
    need(type(profile) is dict and profile.get('provider')==provider and profile.get('symbol')==symbol and
         profile_sha256==sha(canonical(profile)),'profile pin')
    profile_options(profile,provider)
    cal=dict(identity=calendar.identity,start=calendar.start,end=calendar.end,sessions=calendar.sessions)
    need(calendar_sha256==sha(canonical(cal)),'calendar pin')
    pins=[]
    def archives():
        for receipt,raw,pin in items:
            need(len(pins)<200000 and digest(pin) and pin==sha(canonical(receipt)),'receipt pin or count')
            a=archive_for(receipt,raw,provider,symbol,profile)
            pins.append(pin)
            yield a
    # Temporary seekable stage enables whole-stream audit before output.
    with tempfile.TemporaryFile() as stage:
        stream=assemble(provider,symbol,archives(),stage)
        stage.seek(0)
        coverage=audit(stage,calendar,start,end,max_gap_ms)
        need(coverage['quotes']==stream['count'],'quote count')
        blockers=[]
        if not coverage['structural_ready']:blockers.append('OPEN_COVERAGE_HOLD')
        if end-start<min_calendar_days*1440:blockers.append('DURATION_HOLD')
        if not blockers:
            stage.seek(0)
            while True:
                block=stage.read(1024*1024)
                if not block:break
                need(sink.write(block)==len(block),'short corpus write')
    return dict(schema='TBPROVIDERCORPUS01',provider=provider,symbol=symbol,
                lineage=REGISTRY[provider]['lineage'],price_basis=basis,
                start=start,end=end,max_gap_ms=max_gap_ms,min_calendar_days=min_calendar_days,
                calendar_sha256=calendar_sha256,calendar_evidence_sha256=calendar_evidence_sha256,
                profile_sha256=profile_sha256,receipt_sha256=pins,stream=stream,coverage=coverage,
                status='HOLD' if blockers else 'STRUCTURAL_PASS',blockers=blockers,
                upstream_complete=False,execution_qualified=False,economic_qualified=False)
