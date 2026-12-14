"""Offline Linux head publication for Combined; trusted local directory only."""
import fcntl
import json
import os
import re
import stat
import tempfile
from pathlib import Path


SCHEMA = 'TBEXTERNALHEAD01'
LIMIT = 4096


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(x):
    return type(x) is str and re.fullmatch('[0-9a-f]{64}', x) is not None


def pair(x):
    return type(x) is tuple and len(x) == 2 and all(map(digest, x))


def wire(scope, old, pending):
    require(digest(scope) and pair(old), 'scope/head')
    require(pending is None or pair(pending) and pending != old, 'pending')
    return (json.dumps(dict(schema=SCHEMA, scope=scope, committed=old,
                            pending=pending), sort_keys=True,
                       separators=(',', ':'))+'\n').encode('ascii')


class HeadStore:
    """One stable advisory lock; never unlink lock or auto-create missing state."""
    def __init__(self, path, scope, *, initialize=None):
        self.path = Path(path)
        self.scope = scope
        self.lock = None
        self.poisoned = True
        require(digest(scope), 'scope')
        try:
            self.lock = os.open(str(self.path)+'.lock', os.O_RDWR | os.O_CREAT |
                                os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
            require(stat.S_ISREG(os.fstat(self.lock).st_mode), 'lock type')
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if initialize is not None:
                require(pair(initialize), 'initial heads')
                require(not os.path.lexists(self.path), 'already initialized')
                self._write(initialize, None)
            else:
                self._read()
                # Synchronize a visible rename left by an interrupted publisher.
                self._sync_dir()
                self.poisoned = False
        except BaseException:
            self.close()
            raise

    def __enter__(self): return self
    def __exit__(self, *args): self.close()

    def close(self):
        if self.lock is not None:
            os.close(self.lock)
            self.lock = None
        self.poisoned = True

    def _sync_dir(self):
        fd = os.open(self.path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)

    def _read(self):
        fd = os.open(self.path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, 'rb') as f:
            require(stat.S_ISREG(os.fstat(f.fileno()).st_mode), 'head type')
            raw = f.read(LIMIT+1)
        require(len(raw) <= LIMIT, 'head size')
        row = json.loads(raw)
        require(type(row) is dict and row.get('scope') == self.scope, 'head scope')
        old = tuple(row['committed'])
        nxt = None if row['pending'] is None else tuple(row['pending'])
        require(raw == wire(self.scope, old, nxt), 'head wire')
        self.committed, self.pending = old, nxt

    def _write(self, old, nxt):
        raw = wire(self.scope, old, nxt)
        self.poisoned = True
        fd, tmp = tempfile.mkstemp(prefix='.'+self.path.name+'.', dir=self.path.parent)
        try:
            with os.fdopen(fd, 'wb', buffering=0) as f:
                require(f.write(raw) == len(raw), 'short head write')
                os.fsync(f.fileno())
            os.replace(tmp, self.path)
            self._sync_dir()
            self.committed, self.pending = old, nxt
            self.poisoned = False
        finally:
            if os.path.lexists(tmp):
                os.unlink(tmp)

    def ready(self):
        require(self.lock is not None and not self.poisoned, 'head store closed/poisoned')

    def prepare(self, old, reviewed):
        self.ready()
        require(old == self.committed and self.pending is None, 'stale/pending head')
        require(pair(reviewed) and reviewed != old, 'reviewed successor')
        self._write(old, reviewed)

    def resolve(self, old, reviewed, *, appended):
        """Caller must hold journal lock and verify exact old or exact successor."""
        self.ready()
        require(type(appended) is bool and old == self.committed and
                reviewed == self.pending and pair(reviewed), 'pending mismatch')
        self._write(reviewed if appended else old, None)


class Session:
    """Single owner, journal is authoritative; no dual write to V2."""
    def __init__(self, journal_path, head_path, scope):
        from combined_execution_journal import Combined, genesis
        self.journal = None
        self.store = HeadStore(head_path, genesis(scope)[0])
        self.poisoned = True
        try:
            old, nxt = self.store.committed, self.store.pending
            try:
                self.journal = Combined(journal_path, scope, old)
            except ValueError:
                if nxt is None:
                    raise
                self.journal = Combined(journal_path, scope, old, reviewed_successor=nxt)
                self.store.resolve(old, nxt, appended=True)
            else:
                if nxt is not None:
                    self.store.resolve(old, nxt, appended=False)
            self.poisoned = False
        except BaseException:
            self.close()
            raise

    def __enter__(self): return self
    def __exit__(self, *args): self.close()

    def close(self):
        if self.journal is not None:
            self.journal.close()
            self.journal = None
        self.store.close()
        self.poisoned = True

    def append(self, event, rows, reviewed):
        from combined_execution_journal import proposed
        require(not self.poisoned, 'session poisoned')
        old = self.store.committed
        require(proposed(self.store.scope, old, event, rows)[0] == reviewed,
                'reviewed proposal mismatch')
        self.poisoned = True
        self.store.prepare(old, reviewed)
        require(self.journal.append(event, rows, old, reviewed) == reviewed, 'journal result')
        self.store.resolve(old, reviewed, appended=True)
        self.poisoned = False
        return reviewed

    def status(self):
        require(not self.poisoned, 'session poisoned')
        return self.journal.status(self.store.committed)
