"""Offline raw inventory; expected request coverage is not quote coverage."""
import datetime as dt
import json
from pathlib import Path
from archive_receipt_review import canonical, sha, verify

UTC=dt.timezone.utc
EST=dt.timezone(dt.timedelta(hours=-5))
SYMBOLS=('EURUSD','GBPUSD','XAUUSD','XAGUSD')
SCOPES=tuple((p,s) for p in ('dukascopy','histdata','fxcm') for s in
             (SYMBOLS if p!='fxcm' else SYMBOLS[:2]))
LIMIT=128*1024*1024
META=16*1024*1024


def need(ok,msg):
    if not ok: raise ValueError(msg)


def load(path,limit=META):
    with Path(path).open('rb') as f: data=f.read(limit+1)
    need(0<len(data)<=limit,'file size')
    return data


def minute(t):
    return int(t.timestamp())//60


def expected(provider, symbol, calendar, start, end, planner):
    need((provider,symbol) in SCOPES and type(start) is int and type(end) is int and
         0<start<end<=minute(dt.datetime.now(UTC)) and start%60==end%60==0 and
         end-start<=366*1440,'window/scope')
    need(type(calendar) is dict and set(calendar)=={'identity','start','end','sessions'} and
         type(calendar['identity']) is int and calendar['identity']>0 and
         type(calendar['start']) is int and type(calendar['end']) is int and
         calendar['start']<=start<end<=calendar['end'] and
         type(calendar['sessions']) is list and calendar['sessions'],'calendar')
    units={};last=calendar['start']
    for interval in calendar['sessions']:
        need(type(interval) is list and len(interval)==2 and all(type(x) is int for x in interval),'session')
        a,b=interval
        need(last<=a<b<=calendar['end'],'session chronology');last=b
        lo,hi=max(a,start),min(b,end)
        if lo>=hi:continue
        t=dt.datetime.fromtimestamp(lo*60,UTC)
        if provider=='dukascopy': t=t.replace(minute=0,second=0,microsecond=0)
        elif provider=='histdata': t=t.astimezone(EST).replace(day=1,hour=0,minute=0,second=0,microsecond=0)
        else: t=t.replace(hour=0,minute=0,second=0,microsecond=0)-dt.timedelta(days=t.weekday())
        while minute(t)<hi:
            if provider=='dukascopy':
                day=t.date().isoformat();hour=t.hour;week=1;u=t+dt.timedelta(hours=1)
            elif provider=='histdata':
                day=t.date().isoformat();hour=0;week=1;u=t.replace(year=t.year+(t.month==12),month=t.month%12+1)
            else:
                year,week,_=t.isocalendar();day=f'{year:04d}-01-01';hour=0;u=t+dt.timedelta(days=7)
            params=dict(start=day,end=day,kind='tick',interval='M1',hour=hour,week=week)
            request=planner(provider,symbol,**params)
            units[request]=dict(request=request,start=minute(t),end=minute(u),parameters=params)
            t=u
    need(units,'no scheduled acquisition units')
    return sorted(units.values(),key=lambda x:x['start'])


def scan(root,provider,symbol,units,lineage,planner,profile):
    """Account for each expected request; never resolve conflicting raw variants."""
    need((provider,symbol) in SCOPES and profile.get('provider')==provider and
         profile.get('symbol')==symbol,'profile scope')
    by={u['request']:[] for u in units};errors=[];outside=0;cache={}
    scope=Path(root)/provider/symbol
    for path in sorted(scope.glob('*/receipt-*.json')):
        try:
            need(not path.is_symlink() and not path.parent.is_symlink(),'symlink receipt')
            r=json.loads(load(path));p=r['parameters'];reqkeys={'start','end','kind','interval','hour','week'}
            need(type(p) is dict and p.get('provider',provider)==provider and
                 p.get('symbol',symbol)==symbol,'parameters')
            if p.get('kind')=='bar':continue
            need(reqkeys<=p.keys() and p.get('kind')=='tick','tick receipt schema')
            optional={'provider','symbol'}|({'divisor'} if provider=='dukascopy' else set())
            need(p.keys()<=reqkeys|optional and p['interval']=='M1' and type(p['hour']) is int and
                 type(p['week']) is int,'tick parameters')
            if 'divisor' in p:need(type(p['divisor']) is int and p['divisor']==profile.get('divisor'),'divisor mismatch')
            req=planner(provider,symbol,**{k:p[k] for k in reqkeys})
            if req not in by:outside+=1;continue
            need(r['provider']==provider and r['symbol']==symbol and r['lineage']==lineage and
                 r['execution_qualified'] is False and type(r['retrieved_ns']) is int and r['retrieved_ns']>0 and
                 path.name==f"receipt-{r['retrieved_ns']}.json",'receipt scope')
            rawpath=path.parent/'raw.bin'
            need(not rawpath.is_symlink(),'symlink raw')
            if rawpath not in cache:
                data=load(rawpath,LIMIT);cache[rawpath]=(sha(data),len(data))
            h,n=cache[rawpath]
            need(h==path.parent.name==r['sha256'] and type(r['bytes']) is int and r['bytes']==n,'raw digest/size')
            entry=dict(receipt=str(path.resolve()),raw=str(rawpath.resolve()),receipt_sha256=sha(canonical(r)))
            reviewed=True
            if r['request'].startswith('local-import:'):
                v=path.with_name(f"review-{r['retrieved_ns']}.json")
                e=path.with_name(f"evidence-{r['retrieved_ns']}.bin")
                if not v.is_file() or not e.is_file():reviewed=False
                else:
                    verify(r,load(rawpath,LIMIT),json.loads(load(v)),load(e),req)
                    entry.update(review=str(v.resolve()),evidence=str(e.resolve()))
            else:need(r['request']==req,'original request mismatch')
            by[req].append((h,reviewed,entry))
        except (OSError,ValueError,KeyError,TypeError,AttributeError,OverflowError) as e:
            errors.append(dict(receipt=str(path),error=f'{type(e).__name__}: {str(e)[:250]}'))
    rows=[];entries=[]
    for u in units:
        found=by[u['request']];variants=sorted({x[0] for x in found})
        eligible=[x[2] for x in found if x[1]]
        if not found:status='MISSING'
        elif len(variants)>1:status='CONFLICT'
        elif not eligible:status='IMPORT_REVIEW_HOLD'
        else:
            status='PRESENT';entries.append(eligible[0])
        rows.append(dict(**u,status=status,raw_variants=variants,receipts=len(found)))
    counts={s:sum(r['status']==s for r in rows) for s in ('MISSING','CONFLICT','IMPORT_REVIEW_HOLD','PRESENT')}
    ready=counts['PRESENT']==len(units) and not errors
    return dict(schema='TBARCHIVEINVENTORY01',provider=provider,symbol=symbol,
                expected=len(units),counts=counts,rows=rows,errors=errors,outside_receipts=outside,
                status='REQUEST_INVENTORY_PASS' if ready else 'HOLD',
                archives=entries if ready else [],source_authenticated=False,training_qualified=False)
