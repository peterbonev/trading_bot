"""Reviewer-owned Linux generation store; protects against unprivileged actors, not root/storage rollback."""
import fcntl
import json
import os
import secrets
import stat
from retention_pin_authority import canonical, digest, need, record, Floor

LIMIT = 4096


def _directory(path):
    path = os.fspath(path)
    parts = path.split('/')
    need(parts[0] == '' and len(parts) > 1 and all(p not in ('', '.', '..') for p in parts[1:]), 'absolute canonical authority directory')
    fd = os.open('/', os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        for i, part in enumerate(parts[1:]):
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=fd)
            os.close(fd)
            fd = child
            s = os.fstat(fd)
            need(s.st_uid == 0 and (not s.st_mode & 0o022 or (i < len(parts)-2 and s.st_mode & stat.S_ISVTX)), 'untrusted authority directory')
        return fd
    except BaseException:
        os.close(fd)
        raise


def _validated(raw):
    need(0 < len(raw) <= LIMIT, 'authority state size')
    row = json.loads(raw)
    need(type(row) is dict, 'authority record type')
    expected = record(row['scope'], row['heads'], row['generation'], row['review_sha256'], row['roster_sha256'])
    need(raw == canonical(expected), 'noncanonical authority state')
    return expected


def _read(fd):
    with os.fdopen(os.open('current', os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=fd), 'rb') as f:
        s = os.fstat(f.fileno())
        need(stat.S_ISREG(s.st_mode) and s.st_uid == 0 and not s.st_mode & 0o022 and s.st_nlink == 1, 'untrusted authority state')
        return _validated(f.read(LIMIT+1))


def read_current(directory):
    fd = _directory(directory)
    try:
        return _read(fd)
    finally:
        os.close(fd)


def floor(row):
    return Floor(row['generation'], digest(canonical(row)))


def publish(directory, row, expected=None):
    """Explicit genesis or exact-CAS successor. Never call from the trading principal."""
    need(os.geteuid() == 0, 'reviewer privilege required')
    raw = canonical(row)
    row = _validated(raw)
    fd = _directory(directory)
    lock = None
    tmp = None
    try:
        lock = os.open('writer.lock', os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, 0o600, dir_fd=fd)
        s = os.fstat(lock)
        need(stat.S_ISREG(s.st_mode) and s.st_uid == 0 and not s.st_mode & 0o077 and s.st_nlink == 1, 'untrusted authority lock')
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            old = _read(fd)
        except FileNotFoundError:
            old = None
        if old is None:
            need(expected is None and row['generation'] == 1, 'explicit genesis required')
        else:
            need(type(expected) is Floor and floor(old) == expected and row['scope'] == old['scope'] and row['generation'] == old['generation']+1, 'stale/forked/nonmonotonic successor')
        tmp = '.new-' + secrets.token_hex(16)
        with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600, dir_fd=fd), 'wb') as f:
            f.write(raw)
            f.flush()
            os.fchmod(f.fileno(), 0o644)
            os.fsync(f.fileno())
        os.replace(tmp, 'current', src_dir_fd=fd, dst_dir_fd=fd)
        tmp = None
        os.fsync(fd)
        return floor(row)
    finally:
        if tmp is not None:
            try:
                os.unlink(tmp, dir_fd=fd)
            except FileNotFoundError:
                pass
        if lock is not None:
            os.close(lock)
        os.close(fd)
