"""Pinned HistData Generic ASCII monthly paired ticks; diagnostic source, not broker evidence."""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import re
import struct
import zipfile

SYMBOLS={'EURUSD','GBPUSD','USDJPY'}
SCALE=100_000_000
HOUR=3_600_000
MAX_ZIP=512*1024*1024
MAX_CSV=2*1024*1024*1024
MAX_LINE=128
MAX_ROWS=30_000_000
EST=dt.timezone(dt.timedelta(hours=-5))
EPOCH=dt.datetime(1970,1,1,tzinfo=dt.timezone.utc)
ROW=struct.Struct('>Qqq')


def require(ok,why):
    if not ok:raise ValueError(why)


def price(raw):
    require(re.fullmatch(rb'(?:0|[1-9][0-9]{0,5})(?:\.[0-9]{1,8})?',raw) is not None,'PRICE_FORMAT')
    a,_,b=raw.partition(b'.');n=int(a)*SCALE+int(b.ljust(8,b'0'))
    require(n>0,'PRICE_NONPOSITIVE');return n


def row(raw,month):
    require(len(raw)<=MAX_LINE and raw.endswith(b'\n'),'LINE_BOUNDARY')
    fields=raw.rstrip(b'\r\n').split(b',');require(len(fields)==4,'FIELDS')
    stamp,bid,ask,volume=fields
    require(re.fullmatch(rb'[0-9]{8} [0-9]{9}',stamp) is not None and stamp[:6]==month.encode(),'TIME_FORMAT_OR_MONTH')
    t=dt.datetime.strptime(stamp.decode(),'%Y%m%d %H%M%S%f').replace(tzinfo=EST)
    delta=t-EPOCH;ms=(delta.days*86400+delta.seconds)*1000+delta.microseconds//1000
    b,a=price(bid),price(ask);require(0<=ms and b<=a,'CROSSED_OR_TIME')
    require(re.fullmatch(rb'[0-9]{1,18}(?:\.[0-9]{1,8})?',volume) is not None,'VOLUME_FORMAT')
    return ms,b,a


def digest(f):
    f.seek(0);h=hashlib.file_digest(f,'sha256').hexdigest();f.seek(0);return h


def inspect_file(f,symbol,month,sha):
    require(symbol in SYMBOLS and isinstance(month,str) and re.fullmatch(r'20[0-9]{2}(?:0[1-9]|1[0-2])',month),'IDENTITY')
    require(isinstance(sha,str) and re.fullmatch(r'[0-9a-f]{64}',sha),'PIN')
    f.seek(0,2);require(0<f.tell()<=MAX_ZIP,'ARCHIVE_SIZE')
    require(digest(f)==sha,'ARCHIVE_SHA256')
    return f'DAT_ASCII_{symbol}_T_{month}.csv'


def records(f,name,month):
    f.seek(0)
    with zipfile.ZipFile(f) as z:
        members=z.infolist();require(1<=len(members)<=16,'ZIP_MEMBERS')
        require(all(not x.is_dir() and '/' not in x.filename and '\\' not in x.filename and not x.flag_bits&1 for x in members),'ZIP_MEMBER')
        require(len({x.filename for x in members})==len(members),'ZIP_DUPLICATE')
        csvs=[x for x in members if x.filename.lower().endswith('.csv')]
        require(len(csvs)==1 and csvs[0].filename==name,'CSV_IDENTITY')
        info=csvs[0];require(0<info.file_size<=MAX_CSV,'CSV_SIZE')
        prev=-1;count=0
        with z.open(info) as inp:
            while raw:=inp.readline(MAX_LINE+1):
                t,b,a=row(raw,month);require(t>=prev,'TIME_REGRESSION')
                count+=1;require(count<=MAX_ROWS,'ROW_CAPACITY');prev=t
                yield t,b,a
        require(count>0,'EMPTY_ARCHIVE')


def summarize(f,name,month):
    h=hashlib.sha256();n=duplicates=0;first=last=None;hours={}
    for t,b,a in records(f,name,month):
        h.update(ROW.pack(t,b,a));n+=1;duplicates+=t==last
        if first is None:first=t
        last=t;hour=t//HOUR*HOUR;hours[hour]=hours.get(hour,0)+1
    return dict(rows=n,first_ms=first,last_ms=last,duplicate_timestamps=duplicates,observed_hour_counts=[[k,v] for k,v in sorted(hours.items())],paired_sha256=h.hexdigest())


def audit(path,symbol,month,sha):
    with Path(path).open('rb') as f:
        name=inspect_file(f,symbol,month,sha);stats=summarize(f,name,month)
        require(digest(f)==sha,'SOURCE_CHANGED')
    return dict(kind='R166_HISTDATA_PAIR1',venue='histdata_generic_ascii_ticks',symbol=symbol,source_month_est=month,archive_sha256=sha,member=name,price_scale=SCALE,timezone='UTC-05:00_FIXED',volume_policy='UNKNOWN',source_authenticated=False,market_coverage_verified=False,execution_enabled=False,admission='HOLD',**stats)


def paired(path,receipt):
    """Verify entire pinned archive/receipt before yielding. Trusted immutable host input.
    Caller must discard all downstream output on any iterator error, including final hash mismatch.
    """
    with Path(path).open('rb') as f:
        sha=receipt['archive_sha256'];month=receipt['source_month_est'];symbol=receipt['symbol']
        name=inspect_file(f,symbol,month,sha);stats=summarize(f,name,month)
        expected=dict(kind='R166_HISTDATA_PAIR1',venue='histdata_generic_ascii_ticks',symbol=symbol,source_month_est=month,archive_sha256=sha,member=name,price_scale=SCALE,timezone='UTC-05:00_FIXED',volume_policy='UNKNOWN',source_authenticated=False,market_coverage_verified=False,execution_enabled=False,admission='HOLD',**stats)
        require(receipt==expected and digest(f)==sha,'RECEIPT_OR_SOURCE')
        yield from records(f,name,month)
        require(digest(f)==sha,'SOURCE_CHANGED')


def side(path,receipt,index):
    """R95 side iterator shape, with observed pair order intact; no gap filling."""
    require(type(index) is int and index in (0,1),'SIDE')
    for t,b,a in paired(path,receipt):yield t,(b,a)[index],-1


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('archive','symbol','month','sha256'):p.add_argument('--'+k,required=True)
    a=p.parse_args();print(json.dumps(audit(a.archive,a.symbol,a.month,a.sha256),sort_keys=True,indent=2))
