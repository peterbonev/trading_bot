"""Reviewer-owned monotonic publication. Linux DAC boundary; not a TPM counter.

Two separately placed files: floor first, current second. A mismatched pair
never grants. Reviewer is the sole trusted writer; root/whole-volume rollback
is outside this component's guarantees. No automatic genesis after loss.
"""
import fcntl
import json
import os
import stat
import tempfile
from contextlib import contextmanager
from pathlib import Path
from retention_pin_authority import Floor, canonical, digest, need, pin, record

LIMIT = 4096


def validate(row):
    expected = record(row['scope'], row['heads'], row['generation'],
                      row['review_sha256'], row['roster_sha256'])
    need(type(row) is dict and row == expected, 'record shape')
    return expected


def _directory(path, owner):
    p = Path(path)
    need(p.is_absolute() and '..' not in p.parts, 'absolute authority directory')
    fd = os.open('/', os.O_RDONLY | os.O_DIRECTORY)
    try:
        for i, part in enumerate(p.parts[1:]):
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = child
            s = os.fstat(fd)
            need(s.st_uid == owner and (not s.st_mode & 0o022 or
                 (i < len(p.parts)-2 and s.st_mode & stat.S_ISVTX)), 'untrusted authority directory')
        return fd
    except BaseException:
        os.close(fd)
        raise


def read(path, owner):
    path = Path(path)
    d = _directory(path.parent, owner)
    try:
        s = os.fstat(d)
        need(s.st_uid == owner and not s.st_mode & 0o022, 'untrusted state directory')
        fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=d)
        with os.fdopen(fd, 'rb') as f:
            s = os.fstat(f.fileno())
            need(stat.S_ISREG(s.st_mode) and s.st_uid == owner and not s.st_mode & 0o022 and s.st_nlink == 1, 'untrusted state file')
            raw = f.read(LIMIT+1)
            os.fsync(f.fileno())
        os.fsync(d)
        need(0 < len(raw) <= LIMIT, 'state size')
        obj = json.loads(raw)
        need(canonical(obj) == raw, 'state canonical wire')
        return obj
    finally:
        os.close(d)


def floor_for(row):
    validate(row)
    return dict(schema='TBRETENTIONFLOOR01', scope=row['scope'], generation=row['generation'],
                record_sha256=digest(canonical(row)))


def read_floor(path, owner):
    f = read(path, owner)
    need(type(f) is dict and set(f) == {'schema','scope','generation','record_sha256'} and
         f['schema'] == 'TBRETENTIONFLOOR01' and pin(f['scope']) and pin(f['record_sha256']) and
         type(f['generation']) is int and 0 < f['generation'] < 2**64, 'invalid floor')
    return f


def current_record(current, floor, owner):
    a = read_floor(floor, owner)
    row = validate(read(current, owner))
    b = read_floor(floor, owner)
    need(a == b == floor_for(row), 'authority publication pending or rolled back')
    return row


def client_floor(path, owner, scope):
    f = read_floor(path, owner)
    need(f['scope'] == scope, 'floor scope')
    return Floor(f['generation'], f['record_sha256'])


def _publish(path, value, hook, label):
    path = Path(path)
    fd, tmp = tempfile.mkstemp(prefix='.authority-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb', buffering=0) as f:
            os.fchmod(f.fileno(), 0o644)
            raw = canonical(value)
            need(f.write(raw) == len(raw), 'short authority write')
            os.fsync(f.fileno())
        hook(label + ':file_sync')
        os.replace(tmp, path)
        hook(label + ':rename')
        d = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try: os.fsync(d)
        finally: os.close(d)
        hook(label + ':dir_sync')
    finally:
        if os.path.lexists(tmp): os.unlink(tmp)


class Reviewer:
    def __init__(self, current, floor, *, hook=lambda _: None):
        self.current, self.floor = Path(current), Path(floor)
        self.owner, self.hook = os.geteuid(), hook
        need(self.owner == 0, 'reviewer privilege required')
        need(self.current.parent.resolve() != self.floor.parent.resolve(), 'separate state directories required')
        for p in (self.current.parent, self.floor.parent):
            fd = _directory(p, self.owner)
            os.close(fd)

    @contextmanager
    def _lock(self):
        fd = os.open(self.floor.parent / '.reviewer.lock', os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
        try:
            s = os.fstat(fd)
            need(stat.S_ISREG(s.st_mode) and s.st_uid == self.owner and not s.st_mode & 0o077 and s.st_nlink == 1, 'reviewer lock')
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally: os.close(fd)

    def enroll(self, row):
        row = validate(row)
        need(row['generation'] == 1, 'genesis generation')
        with self._lock():
            need(not os.path.lexists(self.current) and not os.path.lexists(self.floor), 'already enrolled or partial genesis HOLD')
            _publish(self.floor, floor_for(row), self.hook, 'floor')
            _publish(self.current, row, self.hook, 'current')
            return current_record(self.current, self.floor, self.owner)

    def advance(self, old, new):
        old, new = validate(old), validate(new)
        need(new['scope'] == old['scope'] and new['generation'] == old['generation']+1, 'successor sequence/scope')
        with self._lock():
            f = read_floor(self.floor, self.owner)
            row = validate(read(self.current, self.owner))
            if f == floor_for(old):
                need(row == old, 'predecessor mismatch')
                _publish(self.floor, floor_for(new), self.hook, 'floor')
            else:
                need(f == floor_for(new) and row in (old,new), 'unreviewed successor or rollback')
                # An interrupted rename may be visible without durable directory publication.
                _publish(self.floor, floor_for(new), self.hook, 'floor')
            _publish(self.current, new, self.hook, 'current')
            return current_record(self.current, self.floor, self.owner)
