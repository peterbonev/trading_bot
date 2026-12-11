"""Linux per-user, exact demo account lease. Close (never unlock) inherited fd."""
from contextlib import contextmanager
import fcntl
import hashlib
import os
from pathlib import Path
import stat


class LeaseBusy(OSError):
    pass


@contextmanager
def account_lease(account, directory=None):
    if not isinstance(account, str) or not account.strip() or account != account.strip():
        raise ValueError('exact nonblank account ID required')
    directory = Path(directory) if directory is not None else Path.home() / '.jforex-session-leases'
    directory.mkdir(mode=0o700, exist_ok=True)
    dfd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        d = os.fstat(dfd)
        if d.st_uid != os.getuid() or stat.S_IMODE(d.st_mode) != 0o700:
            raise PermissionError('lease directory must be owned and mode 0700')
        name = hashlib.sha256(b'jforex-demo-v1\0' + account.encode('utf-8')).hexdigest() + '.lock'
        fd = os.open(name, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK,
                     0o600, dir_fd=dfd)
        try:
            s = os.fstat(fd)
            if not stat.S_ISREG(s.st_mode) or s.st_uid != os.getuid() or s.st_nlink != 1 or stat.S_IMODE(s.st_mode) != 0o600:
                raise PermissionError('unsafe lease file')
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise LeaseBusy('account already has a supervised session') from None
            yield fd
        finally:
            # LOCK_UN would release the shared open-file-description lock even if a JVM survived.
            os.close(fd)
    finally:
        os.close(dfd)
