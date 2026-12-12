"""Bounded offline tick decoding; raw provenance required, never certifies coverage."""
import csv
import datetime as dt
import gzip
import hashlib
import io
import json
import lzma
import math
import struct
import zipfile
from dataclasses import dataclass

UTC = dt.timezone.utc
EST = dt.timezone(dt.timedelta(hours=-5))
LIMIT = 128 * 1024 * 1024
EPOCH = dt.datetime(1970, 1, 1, tzinfo=UTC)


def need(ok, message):
    if not ok:
        raise ValueError(message)


def ms(t):
    need(t.tzinfo is not None and t.utcoffset() is not None, 'timezone required')
    delta = t - EPOCH
    need(delta.microseconds % 1000 == 0, 'submillisecond input needs separate schema')
    return (delta.days*86400 + delta.seconds)*1000 + delta.microseconds//1000


@dataclass(frozen=True)
class Tick:
    timestamp_ms: int
    sequence: int  # ordinal within original payload, NOT exchange sequence
    bid: float
    ask: float
    source: str
    raw_sha256: str
    sampled: bool


def decode(provider, raw, *, symbol, hour_start=None, divisor=None, fxcm_format=None, fxcm_offset_minutes=None):
    need(isinstance(raw, bytes) and 0 < len(raw) <= LIMIT, 'raw size')
    digest = hashlib.sha256(raw).hexdigest()
    sampled = provider == 'biquote'
    if provider == 'dukascopy':
        need(isinstance(hour_start, dt.datetime) and hour_start.utcoffset() == dt.timedelta(0)
             and hour_start.minute == hour_start.second == hour_start.microsecond == 0
             and type(divisor) is int and divisor > 0, 'explicit UTC hour and price divisor')
        with lzma.LZMAFile(io.BytesIO(raw)) as f:
            data = f.read(LIMIT+1)
        need(len(data) <= LIMIT and len(data) % 20 == 0, 'BI5 length')
        def rows():
            for offset, ask, bid, av, bv in struct.iter_unpack('>IIIff', data):
                need(offset < 3600000 and all(math.isfinite(v) and v >= 0 for v in (av,bv)), 'BI5 record')
                yield ms(hour_start)+offset, bid/divisor, ask/divisor, 'dukascopy'
    elif provider == 'histdata':
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            files = [x for x in z.infolist() if x.filename.upper().endswith('.CSV')]
            need(len(files)==1 and files[0].file_size <= LIMIT, 'single bounded tick CSV required')
            need(files[0].filename.rsplit('/',1)[-1].upper().startswith('DAT_ASCII_'+symbol.upper()+'_T_'), 'HistData symbol/type mismatch')
            with z.open(files[0]) as f: data=f.read(LIMIT+1)
        need(len(data)<=LIMIT,'ZIP length')
        def rows():
            for r in csv.reader(io.StringIO(data.decode('ascii'))):
                need(len(r)==4 and len(r[0])==18,'HistData tick schema')
                t=dt.datetime.strptime(r[0],'%Y%m%d %H%M%S%f').replace(tzinfo=EST)
                yield ms(t),float(r[1]),float(r[2]),'histdata-unknown-upstream'
    elif provider == 'fxcm':
        need(isinstance(fxcm_format,str) and fxcm_format and type(fxcm_offset_minutes) is int
             and -1440 < fxcm_offset_minutes < 1440,'explicit FXCM timestamp format and offset')
        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as f: data=f.read(LIMIT+1)
        need(len(data)<=LIMIT,'gzip length')
        def rows():
            reader=csv.DictReader(io.StringIO(data.decode('utf-8-sig')))
            need(reader.fieldnames is not None,'FXCM header')
            names={n.strip().lower():n for n in reader.fieldnames}
            need(len(names)==len(reader.fieldnames) and {'datetime','bid','ask'}<=names.keys(),'FXCM tick schema')
            zone=dt.timezone(dt.timedelta(minutes=fxcm_offset_minutes))
            for r in reader:
                t=dt.datetime.strptime(r[names['datetime']],fxcm_format)
                need(t.tzinfo is None,'conflicting FXCM offset')
                yield ms(t.replace(tzinfo=zone)),float(r[names['bid']]),float(r[names['ask']]),'fxcm'
    elif provider == 'biquote':
        data=json.loads(raw)
        need(isinstance(data,list),'Biquote history array')
        def rows():
            for r in data:
                need(r.get('symbol')==symbol.upper() and isinstance(r.get('source'),str) and r['source'].strip(),'Biquote provenance')
                t=dt.datetime.fromisoformat(r['timestamp'].replace('Z','+00:00'))
                yield ms(t),float(r['bid']),float(r['ask']),r['source']
    else:
        raise ValueError('not a supported tick decoder')
    last=0
    for i,(t,b,a,source) in enumerate(rows()):
        need(t>0 and t>=last and math.isfinite(b) and math.isfinite(a) and 0<b<=a,'tick order/price')
        last=t
        yield Tick(t,i,b,a,source,digest,sampled)
