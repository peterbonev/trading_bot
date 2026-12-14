"""Experimental single-file execution/allocation publication, offline only."""
import fcntl
import json
import os
import stat
from pathlib import Path
from demo_execution_journal import canonical, LIMIT
from demo_position_reconciliation import need, pin
from scoped_execution_journal import scope_pin, head_valid
from incremental_position_allocation import Cursor, step_pin

MAX_RECORD = 3 * LIMIT


def genesis(scope):
    return (scope_pin(scope), Cursor(scope).head)


def header(scope):
    return canonical(dict(schema='TBCOMBINEDJOURNAL01', scope=scope))+b'\n'


def proposed(scope_hash, heads, event, rows):
    need(len(canonical(event)) <= LIMIT, 'event budget')
    receipt = dict(scope_sha256=scope_hash, head=pin(dict(prev=heads[0], event=event)),
                   sequence=event['seq'], appended=True, order_authorized=False,
                   production_qualified=False)
    step = step_pin(heads[1], receipt, rows)
    raw = canonical(dict(event=event, receipt=receipt, allocations=rows, step=step))+b'\n'
    need(len(raw)<=MAX_RECORD, 'record budget')
    return (receipt['head'], step), raw, receipt


def create(path, scope):
    path = Path(path)
    heads = genesis(scope)
    with path.open('xb', buffering=0) as f:
        raw = header(scope)
        need(f.write(raw)==len(raw), 'short header')
        os.fsync(f.fileno())
    fd = os.open(path.parent, os.O_RDONLY|os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
    return heads


def valid_heads(heads):
    return type(heads) is tuple and len(heads)==2 and all(head_valid(x) for x in heads)


class Combined:
    def __init__(self, path, scope, trusted, *, reviewed_successor=None, allow_missing_successor=False):
        need(valid_heads(trusted), 'trusted heads')
        need(reviewed_successor is None or valid_heads(reviewed_successor)
             and reviewed_successor!=trusted, 'reviewed successor')
        need(type(allow_missing_successor) is bool and
             (not allow_missing_successor or reviewed_successor is not None), 'recovery mode')
        self._scope = scope_pin(scope)
        self._cursor = Cursor(scope)
        self._heads = genesis(scope)
        self._file = None
        self._poisoned = True
        self.recovered = False
        try:
            fd = os.open(path, os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK)
            self._file = os.fdopen(fd, 'r+b', buffering=0)
            f = self._file
            fcntl.flock(f, fcntl.LOCK_EX|fcntl.LOCK_NB)
            need(stat.S_ISREG(os.fstat(f.fileno()).st_mode), 'file type')
            # Read-ahead only: the locked writer stays unbuffered.
            with os.fdopen(os.dup(f.fileno()), 'rb', buffering=65536) as reader:
                need(reader.readline(MAX_RECORD+1)==header(scope), 'scope mismatch')
                reached = self._heads==trusted
                while raw := reader.readline(MAX_RECORD+1):
                    need(len(raw)<=MAX_RECORD and raw.endswith(b'\n'), 'torn or oversized record')
                    row = json.loads(raw)
                    nxt, expected, receipt = proposed(self._scope, self._heads,
                                                       row['event'], row['allocations'])
                    need(raw==expected, 'record mismatch')
                    if reached:
                        need(not self.recovered and nxt==reviewed_successor, 'unreviewed tail')
                        self.recovered = True
                    self._cursor.advance(row['event'], receipt, row['allocations'], nxt[1])
                    self._heads = nxt
                    if nxt==trusted:
                        reached = True
            need(reached, 'trusted prefix missing')
            need(reviewed_successor is None or self.recovered or allow_missing_successor, 'reviewed successor missing')
            if self.recovered:
                os.fsync(f.fileno())
            self._end = f.tell()
            self._poisoned = False
        except BaseException:
            self.close()
            raise

    def __enter__(self): return self
    def __exit__(self, *args): self.close()
    def close(self):
        if self._file is not None:
            self._file.close()
            self._file = None

    def _ready(self, trusted):
        need(self._file is not None and not self._poisoned, 'closed or poisoned')
        need(trusted==self._heads, 'stale heads')
        need(os.fstat(self._file.fileno()).st_size==self._end, 'file size changed')

    def append(self, event, rows, trusted, reviewed_next, _before_write=None):
        self._ready(trusted)
        nxt, raw, receipt = proposed(self._scope, self._heads, event, rows)
        need(nxt==reviewed_next, 'next heads not reviewed')
        # Session may durably prepare the already-reviewed head here, before
        # cursor mutation or journal publication. Cursor independently rechecks
        # the event and allocation receipt; all five sync barriers remain.
        if _before_write is not None:
            _before_write(nxt)
        # Any failure after semantic validation begins requires reopen.
        self._poisoned = True
        self._cursor.advance(event, receipt, rows, nxt[1])
        f = self._file
        f.seek(self._end)
        need(f.write(raw)==len(raw), 'short append')
        os.fsync(f.fileno())
        self._end += len(raw)
        self._heads = nxt
        self._poisoned = False
        return nxt

    def status(self, trusted):
        self._ready(trusted)
        return self._cursor.status(*self._heads)
