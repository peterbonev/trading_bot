"""Offline canonical admission for bar and reference records.
Explicit mappings are required until each provider's live schema is verified.
No synthetic spread, implicit timezone, sorting, forward fill or availability date.
"""
import csv
import datetime as dt
import gzip
import hashlib
import io
import json
import math
import re
import zipfile
from dataclasses import dataclass
from anonymous_acquisition import REGISTRY
from anonymous_ticks import ms, UTC

LIMIT=128*1024*1024
BAR_PROVIDERS=frozenset(p for p,r in REGISTRY.items() if "bar" in r["kind"].split("+") and r["access"]!="hold")
REFERENCE_PROVIDERS=frozenset(p for p,r in REGISTRY.items() if r["kind"] in ("reference","macro"))

def require(ok,message):
    if not ok:raise ValueError(message)

def payload(raw,compression):
    require(type(raw) is bytes and 0<len(raw)<=LIMIT,"raw size")
    if compression=="gzip":
        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as f:raw=f.read(LIMIT+1)
    elif compression=="zip":
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            members=[i for i in z.infolist() if i.filename.lower().endswith(".csv")]
            require(len(members)==1 and members[0].file_size<=LIMIT,"one bounded CSV member")
            with z.open(members[0]) as f:raw=f.read(LIMIT+1)
    else:require(compression=="none","compression")
    require(0<len(raw)<=LIMIT,"expanded size")
    return raw

def rows(raw,format="csv",compression="none",path=(),delimiter=","):
    data=payload(raw,compression).decode("utf-8-sig")
    if format=="json":
        obj=json.loads(data)
        for key in path:
            require(type(obj) is dict and key in obj,"JSON path")
            obj=obj[key]
        require(type(obj) is list and all(type(r) is dict for r in obj),"JSON row array")
        yield from obj
    else:
        require(format=="csv" and len(delimiter)==1 and not path,"CSV format")
        r=csv.DictReader(io.StringIO(data),delimiter=delimiter)
        require(r.fieldnames and len(set(r.fieldnames))==len(r.fieldnames),"CSV header")
        for row in r:
            require(None not in row and None not in row.values(),"CSV row width")
            yield row

def stamp(value,fmt,offset):
    require(type(value) is str,"timestamp text")
    if fmt=="iso":
        t=dt.datetime.fromisoformat(value.replace("Z","+00:00"))
    else:t=dt.datetime.strptime(value,fmt)
    if t.tzinfo is None:
        require(type(offset) is int and -1440<offset<1440,"explicit fixed UTC offset required")
        t=t.replace(tzinfo=dt.timezone(dt.timedelta(minutes=offset)))
    else:require(offset is None,"conflicting timezone")
    return ms(t)

def positive(x):
    v=float(x);require(math.isfinite(v) and v>0,"positive finite price");return v

@dataclass(frozen=True)
class Candle:
    provider:str
    upstream:str
    symbol:str
    price_basis:str
    start_ms:int
    end_ms:int
    open:float
    high:float
    low:float
    close:float
    raw_sha256:str
    synthetic:bool
    execution_qualified:bool=False

def candles(provider,raw,*,symbol,upstream,basis,minutes,fields,timestamp_kind,fmt="iso",offset=None,format="csv",compression="none",path=(),delimiter=",",synthetic=False):
    """Fixed-duration bars only. Daily/session bars need an explicit calendar adapter.
    All rows validated before return. No partial normalized output.
    Fields maps canonical timestamp/open/high/low/close to source column names.
    """
    require(provider in BAR_PROVIDERS and type(minutes) is int and minutes in (1,5,15,30,60,240),"bar provider/timeframe")
    require(isinstance(symbol,str) and symbol and isinstance(upstream,str) and upstream.strip() and upstream!="unknown","explicit symbol/feed")
    lineage=REGISTRY[provider]["lineage"]
    if lineage=="dukascopy":require(upstream=="dukascopy","upstream mismatch")
    if provider=="candl":require(type(synthetic) is bool and synthetic,"mixed synthetic dataset remains flagged")
    require(basis in ("bid","ask","midpoint","trade","unknown") and timestamp_kind in ("start","end") and type(synthetic) is bool,"basis/timestamp convention")
    require(set(fields)=={"timestamp","open","high","low","close"} and len(set(fields.values()))==5,"field mapping")
    digest=hashlib.sha256(raw).hexdigest();out=[];previous=0;duration=minutes*60000
    for r in rows(raw,format,compression,path,delimiter):
        t=stamp(r[fields["timestamp"]],fmt,offset)
        a=t if timestamp_kind=="start" else t-duration
        b=a+duration
        o,h,l,c=(positive(r[fields[k]]) for k in ("open","high","low","close"))
        require(a>0 and a>=previous and a%60000==0 and l<=min(o,c)<=max(o,c)<=h,"bar chronology/geometry")
        out.append(Candle(provider,upstream,symbol,basis,a,b,o,h,l,c,digest,synthetic))
        previous=b
    require(bool(out),"no bars")
    return tuple(out)

@dataclass(frozen=True)
class Reference:
    provider:str
    series:str
    period:str
    value:float
    unit:str
    available_ms:int|None
    raw_sha256:str
    execution_qualified:bool=False

def references(provider,raw,*,series,unit,period_field,value_field,format="csv",compression="none",path=(),delimiter=","):
    """Observational dates are NOT publication times. No causal feature admission.
    Multi-series data (e.g. COT) must be filtered to one series before mapping.
    """
    require(provider in REFERENCE_PROVIDERS and series and unit and period_field!=value_field,"reference schema")
    digest=hashlib.sha256(raw).hexdigest();out=[];previous=""
    for r in rows(raw,format,compression,path,delimiter):
        period=r[period_field]
        require(type(period) is str and re.fullmatch(r"\d{4}(?:-\d{2}(?:-\d{2})?)?",period) and period>previous,"unique ordered period")
        if len(period)==10:dt.date.fromisoformat(period)
        elif len(period)==7:dt.date.fromisoformat(period+"-01")
        v=r[value_field]
        previous=period
        if v in ("",".",None,"NA"):continue
        value=float(v);require(math.isfinite(value),"nonfinite reference")
        out.append(Reference(provider,series,period,value,unit,None,digest))
    require(bool(out),"no reference observations")
    return tuple(out)

def causal_reference(record,asof_ms):
    # This importer deliberately never supplies a historical release/vintage time.
    return record.available_ms is not None and record.available_ms<=asof_ms
