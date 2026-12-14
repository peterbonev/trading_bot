"""Linux offline demo journal V2: scoped genesis, locked incremental append, reviewed recovery."""
import fcntl
import json
import os
import re
import stat
from pathlib import Path
from demo_execution_journal import Ledger, LIMIT, canonical
from demo_position_reconciliation import need, pin, uint


def scope_pin(scope):
    need(type(scope) is dict and set(scope)=={'schema','environment','broker','account_alias','journal_id'} and
         scope['schema']=='TBDEMOJOURNALSCOPE02' and scope['environment']=='demo' and
         all(type(scope[k]) is str and 0<len(scope[k])<=128 and scope[k].strip()==scope[k]
             for k in ('broker','account_alias','journal_id')), 'journal scope')
    return pin(scope)


def head_valid(h):
    return type(h) is str and re.fullmatch('[0-9a-f]{64}',h) is not None


def record(prev,event):
    body=dict(prev=prev,event=event)
    return canonical(dict(body,hash=pin(body)))+b'\n'


def create(path,scope):
    """Exclusive creation and sync of file and containing directory."""
    path=Path(path);h=scope_pin(scope)
    raw=canonical(scope)+b'\n';need(len(raw)<=LIMIT,'header size')
    with path.open('xb',buffering=0) as f:
        need(f.write(raw)==len(raw),'short header');os.fsync(f.fileno())
    d=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(d)
    finally:os.close(d)
    return h


class Journal:
    def __init__(self,path,scope,trusted_head,*,reviewed_successor=None):
        """Open exact trusted head, or one independently pinned complete successor.
        A torn record, unrelated successor or extra tail is always HOLD.
        All participants must honor the advisory exclusive file lock.
        """
        h=scope_pin(scope);need(head_valid(trusted_head),'trusted head')
        need(reviewed_successor is None or head_valid(reviewed_successor) and reviewed_successor!=trusted_head,'successor pin')
        self._file=None;self._poisoned=True;self._ledger=Ledger();self._ledger.head=h
        try:
            fd=os.open(path,os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK)
            self._file=os.fdopen(fd,'r+b',buffering=0)
            f=self._file;fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
            need(stat.S_ISREG(os.fstat(f.fileno()).st_mode),'journal file type')
            need(f.readline(LIMIT+1)==canonical(scope)+b'\n','scope mismatch')
            reached=h==trusted_head;recovered=False
            while line:=f.readline(LIMIT+1):
                need(len(line)<=LIMIT and line.endswith(b'\n'),'torn or oversized record')
                row=json.loads(line);event=row['event'];prev=self._ledger.head
                need(line==record(prev,event),'canonical chain mismatch')
                next_head=row['hash']
                if reached:
                    need(not recovered and next_head==reviewed_successor,'unreviewed successor')
                    recovered=True
                need(self._ledger.apply(event),'duplicate in journal')
                self._ledger.head=next_head
                if next_head==trusted_head:reached=True
            need(reached,'trusted prefix missing')
            need(reviewed_successor is None or recovered,'reviewed successor missing')
            if recovered:os.fsync(f.fileno())
            self.recovered=recovered;self.scope_sha256=h;self._end=f.tell();self._poisoned=False
        except BaseException:
            self.close();raise
    def __enter__(self):return self
    def __exit__(self,*args):self.close()
    def close(self):
        if self._file is not None:self._file.close();self._file=None
    def _ready(self):
        need(self._file is not None and not self._poisoned,'journal closed or poisoned')
        need(os.fstat(self._file.fileno()).st_size==self._end,'journal size changed')
    def status(self):
        self._ready();return dict(self._ledger.result(),scope_sha256=self.scope_sha256,recovered=self.recovered)
    def append(self,event,expected_head):
        """Append one event; retain returned head externally before next append.
        On write/sync failure the handle is poisoned and must be reopened.
        Returns constant-size acknowledgement, not a full inventory scan.
        """
        self._ready();l=self._ledger;need(expected_head==l.head,'stale caller head')
        raw=record(l.head,event);need(len(raw)<=LIMIT,'record size')
        if not l.apply(event):return self._receipt(False)
        self._poisoned=True;f=self._file
        f.seek(self._end);need(f.write(raw)==len(raw),'short journal append');os.fsync(f.fileno())
        l.head=pin(dict(prev=l.head,event=event));self._end+=len(raw);self._poisoned=False
        return self._receipt(True)
    def _receipt(self,appended):
        return dict(scope_sha256=self.scope_sha256,head=self._ledger.head,sequence=self._ledger.seq,
                    appended=appended,order_authorized=False,production_qualified=False)
