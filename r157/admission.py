"""Offline, mock-only journal-bound risk evidence. Never creates an order intent."""
import datetime as dt
import fcntl
import hashlib
import json
import os
import re
import sqlite3
import stat
from contextlib import contextmanager, closing
from pathlib import Path
from r141.replay import unpack
from r155.handoff import digest, integer, require
from r156.bridge import evaluate

BINDING = 'MOCK_SERVER|MOCK_FEED|MOCK_TRADE|MOCK_TRADE'
BLOCKERS = ['INVENTORY_UNQUALIFIED','INSTRUMENT_STATUS_UNQUALIFIED','BROKER_PROTECTION_UNQUALIFIED']

def private(path, directory=False):
    path=Path(path);s=path.lstat()
    require((stat.S_ISDIR(s.st_mode) if directory else stat.S_ISREG(s.st_mode) and s.st_nlink==1)
            and s.st_uid==os.getuid() and not s.st_mode&0o077,'PRIVATE_PATH')
    return path

@contextmanager
def lease(root):
    root=private(root,True);p=private(root/'writer.lock')
    fd=os.open(p,os.O_RDWR|os.O_NOFOLLOW|os.O_CLOEXEC)
    try:
        s=os.fstat(fd);require(stat.S_ISREG(s.st_mode) and s.st_nlink==1 and s.st_uid==os.getuid() and not s.st_mode&0o077,'PRIVATE_LOCK')
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        yield root
    finally:os.close(fd)

def reader(root,name):
    p=private(private(root,True)/name)
    # Existing R141/R152 use DELETE journals. No unqualified WAL/recovery sidecars.
    for suffix in ('-wal','-shm','-journal'):
        require(not os.path.lexists(str(p)+suffix),'DATABASE_SIDECAR')
    db=sqlite3.connect(p.resolve().as_uri()+'?mode=ro',uri=True,timeout=1)
    try:
        db.execute('PRAGMA query_only=ON');db.execute('BEGIN')
        require(db.execute('PRAGMA quick_check').fetchall()==[('ok',)],'DATABASE_INTEGRITY')
        return db
    except BaseException:db.close();raise

def archive(db,key):
    require(isinstance(key,str) and re.fullmatch('[0-9a-f]{64}',key),'REVIEW_KEY')
    row=db.execute('SELECT payload,sha FROM reviews WHERE id=?',(key,)).fetchone()
    require(row is not None,'REVIEW_MISSING');body,sha=row
    require(isinstance(body,bytes) and len(body)<=8*1024*1024 and hashlib.sha256(body).hexdigest()==sha,'REVIEW_DIGEST')
    x=json.loads(body);s,d,r=x['snapshot'],x['decision'],x['review']
    require(digest(x)==sha and digest([s['feed_epoch'],s['trade_epoch'],d['symbol'],d['sequence'],d['signal_ms']])==key,'REVIEW_IDENTITY')
    require(r==dict(kind='R152_REVIEW1',snapshot_sha256=digest(s),decision_sha256=digest(d),observation_checks_pass=True,
                    blockers=BLOCKERS,risk_admission='HOLD',execution_enabled=False),'REVIEW_NOT_READY')
    return s,d,sha

def fixed(text,scale=8):
    require(isinstance(text,str) and re.fullmatch(r'-?[0-9]+(?:\.[0-9]+)?',text) and len(text)<=40,'FIX_DECIMAL')
    neg=text.startswith('-');a,_,b=text.lstrip('-').partition('.')
    require(len(b)<=scale,'FIX_PRECISION');n=int(a)*10**scale+int(b.ljust(scale,'0') or '0')
    return integer(-n if neg else n,-(2**63-1))

def quote_ms(t):
    require(re.fullmatch(r'[0-9]{8}-[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{3})?',t),'FIX_TIME')
    x=dt.datetime.strptime(t,'%Y%m%d-%H:%M:%S'+('.%f' if '.' in t else '')).replace(tzinfo=dt.timezone.utc)
    delta=x-dt.datetime(1970,1,1,tzinfo=dt.timezone.utc)
    return delta.days*86400000+delta.seconds*1000+delta.microseconds//1000

def bind(db,s):
    require(db.execute("SELECT v FROM meta WHERE k='binding'").fetchall()==[(BINDING,)],'MOCK_BINDING')
    require(db.execute('PRAGMA foreign_key_check').fetchone() is None,'JOURNAL_REFERENCES')
    epochs={'F':integer(s['feed_epoch'],1),'T':integer(s['trade_epoch'],1)}
    require(dict(db.execute('SELECT channel,MAX(id) FROM epochs GROUP BY channel'))==epochs,'EPOCH_MISMATCH')
    require(db.execute('SELECT COUNT(*) FROM epochs e LEFT JOIN epoch_end z ON z.epoch=e.id WHERE z.epoch IS NULL').fetchone()[0]==0,'UNFINISHED_EPOCH')
    for ep in epochs.values():
        require(db.execute('SELECT reason FROM epoch_end WHERE epoch=?',(ep,)).fetchall()==[('CONTROLLED',)],'UNCLEAN_EPOCH')
    unresolved=db.execute('SELECT COUNT(*) FROM intents i LEFT JOIN receipts r ON i.id=r.id WHERE r.id IS NULL').fetchone()[0]
    require(unresolved==0,'UNRESOLVED_COMMANDS')
    # R157 intentionally covers only order-free observations; no inferred broker completeness.
    require(not s['orders'],'ORDER_EVIDENCE_UNQUALIFIED')
    books={};statuses={};account=None;exposures={};evidence=[]
    for ch,ep in epochs.items():
        high=integer(s['feed_sequence' if ch=='F' else 'trade_sequence'],1)
        rows=db.execute('SELECT seq,kind,payload FROM events WHERE epoch=? AND seq<=? ORDER BY seq',(ep,high)).fetchmany(10001)
        require(0<len(rows)<=10000 and rows[-1][0]==high,'JOURNAL_PREFIX')
        for seq,kind,raw in rows:
            f,g=unpack(raw);require(f.get(35)==kind and f.get(34)==str(seq),'JOURNAL_METADATA')
            evidence.append([ep,seq,kind,raw])
            if ch=='F' and kind=='AI':
                require(f[537] in ('1','2'),'STATUS_VALUE');statuses[f[55]]=(ep,seq,f[537])
                if f[537]!='1':books.pop(f[55],None)
            elif ch=='F' and kind=='W':
                p=f[55]
                require(statuses.get(p,(0,0,'2'))[2]=='1','BOOK_STATUS')
                require(db.execute('SELECT 1 FROM accepted_books WHERE epoch=? AND seq=?',(ep,seq)).fetchone()==(1,),'BOOK_NOT_ACCEPTED')
                bids=[fixed(v[270]) for v in g if v[269]=='0'];asks=[fixed(v[270]) for v in g if v[269]=='1']
                require(bids and asks and len(bids)+len(asks)==len(g) and 0<max(bids)<=min(asks),'BOOK_VALUES')
                books[p]=(ep,seq,quote_ms(f[52]),max(bids),min(asks))
            elif ch=='T' and kind=='U2':
                require(f[7004]=='MOCK_TRADE','ACCOUNT_IDENTITY');account=(f[15],fixed(f[7007]),fixed(f[7006]),fixed(f[7005],0))
            elif ch=='T' and kind=='U3':
                require(f[7004]=='MOCK_TRADE','ACCOUNT_IDENTITY');exposures[f[55]]=(fixed(f[7008]),fixed(f[44]))
            else:raise ValueError('JOURNAL_EVENT_UNQUALIFIED')
    a=s['account'];require(a is not None and account==tuple(a[k] for k in ('currency','equity','margin','leverage')),'ACCOUNT_MISMATCH')
    require(exposures=={k:(v['amount'],v['price']) for k,v in s['exposures'].items()},'EXPOSURE_MISMATCH')
    require(statuses=={k:(v['epoch'],v['sequence'],v['status']) for k,v in s['instrument_status'].items()},'STATUS_MISMATCH')
    require(books=={k:tuple(v[z] for z in ('epoch','sequence','at','bid','ask')) for k,v in s['books'].items()},'BOOK_MISMATCH')
    # R141 does not store monotonic receipt times: those remain archive assertions.
    return unresolved,digest(evidence)

def store(root,key,record):
    root=private(root,True);p=root/'risk-diagnostics.sqlite'
    try:fd=os.open(p,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600);os.close(fd)
    except FileExistsError:pass
    private(p)
    for suffix in ('-wal','-shm','-journal'):
        require(not os.path.lexists(str(p)+suffix),'RESULT_SIDECAR')
    body=json.dumps(record,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii');sha=hashlib.sha256(body).hexdigest()
    with closing(sqlite3.connect(p,timeout=1,isolation_level=None)) as db:
        db.execute('PRAGMA journal_mode=DELETE');db.execute('PRAGMA synchronous=FULL')
        require(db.execute('PRAGMA quick_check').fetchall()==[('ok',)],'RESULT_INTEGRITY')
        db.execute('CREATE TABLE IF NOT EXISTS diagnostics(id TEXT PRIMARY KEY,payload BLOB NOT NULL,sha TEXT NOT NULL)')
        db.execute('BEGIN IMMEDIATE')
        try:
            old=db.execute('SELECT payload,sha FROM diagnostics WHERE id=?',(key,)).fetchone()
            require(old is None or old==(body,sha),'DIAGNOSTIC_CONFLICT')
            if old is None:db.execute('INSERT INTO diagnostics VALUES(?,?,?)',(key,body,sha))
            db.execute('COMMIT')
        except BaseException:db.execute('ROLLBACK');raise
    return old is None

def run(journal_root,archive_root,output_root,key,*,binary,cap):
    """Historical decision-time evaluation only, while holding the existing journal writer lease."""
    try:
        with lease(journal_root) as root, closing(reader(root,'events.sqlite')) as j, closing(reader(archive_root,'diagnostics.sqlite')) as a:
            s,d,sha=archive(a,key);unresolved,prefix=bind(j,s)
            executable=Path(binary).resolve(strict=True)
            with executable.open('rb') as f:binary_sha=hashlib.file_digest(f,'sha256').hexdigest()
            result=evaluate(s,d,binary=executable,now=s['captured_ms'],cap=cap,unresolved=unresolved)
            with executable.open('rb') as f:require(hashlib.file_digest(f,'sha256').hexdigest()==binary_sha,'BINARY_CHANGED')
            require(result['admission']=='HOLD' and result['execution_enabled'] is False,'DIAGNOSTIC_BOUNDARY')
            record=dict(kind='R157_ARCHIVED_RISK1',review_id=key,archive_sha256=sha,journal_prefix_sha256=prefix,
                        unresolved=unresolved,binary_sha256=binary_sha,replay_only=True,inventory_complete=False,execution_enabled=False,admission='HOLD',risk=result)
            # Errors are retryable offline; do not make a transient binary failure an immutable decision.
            require(result['reason'] in ('FIXTURE_MATH_ONLY','FIXTURE_RISK_VETO'),'RISK_INPUT_OR_ENGINE_HOLD')
            new=store(output_root,key,record)
            return dict(record,persisted=True,new=new)
    except (OSError,ValueError,KeyError,TypeError,AttributeError,sqlite3.Error,OverflowError) as e:
        return dict(kind='R157_ARCHIVED_RISK1',persisted=False,admission='HOLD',execution_enabled=False,
                    inventory_complete=False,reason=str(e) if isinstance(e,ValueError) else type(e).__name__)
