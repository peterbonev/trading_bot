"""R93 append-only tick pages and resumable pagination (POSIX filesystem).
No credentials, network or order API in this module. Provider callbacks are data-only.
"""
import hashlib
import json
import os
import re
import struct
import tempfile
from dataclasses import dataclass
from pathlib import Path

MAGIC = b'R93TICK1'
HEADER = struct.Struct('<8sII')  # magic, metadata bytes, record count
RECORD = struct.Struct('<Qqq')  # UTC ms, integer price, integer volume (-1 = unavailable)
MAX_SPAN = 7 * 86400000
MAX_RECORDS = 2_000_000


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def identifier(s):
    if not isinstance(s, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}', s):
        raise ValueError('invalid identifier')
    return s


def bounds(start, end):
    if type(start) is not int or type(end) is not int or not 0 <= start < end <= 2**63-1:
        raise ValueError('invalid half-open UTC millisecond window')


@dataclass(frozen=True)
class Stream:
    venue: str
    symbol: str
    side: str
    contract: str
    price_scale: int = 100000000
    volume_scale: int = 100000000

    def __post_init__(self):
        for s in (self.venue, self.symbol, self.contract): identifier(s)
        if self.side not in ('bid', 'ask'): raise ValueError('invalid side')
        for n in (self.price_scale, self.volume_scale):
            if type(n) is not int or n not in (1,10,100,1000,10000,100000,1000000,10000000,100000000):
                raise ValueError('invalid decimal scale')

    def identity(self): return dict(vars(self))


@dataclass(frozen=True)
class Page:
    rows: tuple
    has_more: bool
    source_sha256: str


def validate(page, start, end):
    if not isinstance(page, Page) or type(page.has_more) is not bool:
        raise ValueError('explicit provider completeness flag required')
    if not isinstance(page.source_sha256, str) or not re.fullmatch('[0-9a-f]{64}', page.source_sha256):
        raise ValueError('invalid source digest')
    if not isinstance(page.rows, tuple) or len(page.rows) > MAX_RECORDS:
        raise ValueError('invalid or oversized record collection')
    prev = start
    for row in page.rows:
        if not isinstance(row, tuple) or len(row) != 3 or any(type(v) is not int for v in row):
            raise ValueError('invalid integer record')
        t, p, v = row
        if not prev <= t < end or not 0 < p <= 2**63-1 or not -1 <= v <= 2**63-1:
            raise ValueError('invalid tick ordering, bounds, price or volume')
        prev = t


def syncdir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try: os.fsync(fd)
    finally: os.close(fd)


def mkdir_durable(path):
    if path.is_dir(): return
    mkdir_durable(path.parent)
    try: path.mkdir()
    except FileExistsError:
        if not path.is_dir(): raise
    syncdir(path.parent)


def immutable(path, data):
    """Publish fully flushed bytes without overwrite; identical replay is allowed."""
    mkdir_durable(path.parent)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix='.pending-', delete=False) as f:
        tmp = Path(f.name)
        try: f.write(data); f.flush(); os.fsync(f.fileno())
        except BaseException: tmp.unlink(missing_ok=True); raise
    try:
        try: os.link(tmp, path)
        except FileExistsError:
            if path.read_bytes() != data: raise ValueError('immutable content conflict')
        syncdir(path.parent)
    finally: tmp.unlink(missing_ok=True)


class Store:
    def __init__(self, root, stream):
        self.stream = stream
        self.root = Path(root) / stream.venue / stream.symbol / stream.contract / stream.side
        self.identity = stream.identity()
        immutable(self.root / 'stream.json', canonical(self.identity))

    def path(self, start, end):
        bounds(start, end)
        return self.root / f'{start}-{end}.bin'

    def encode(self, start, end, page, split=False):
        bounds(start, end); validate(page, start, end)
        if split != page.has_more: raise ValueError('partial page cannot be committed as complete')
        meta = canonical(dict(stream=self.identity, start=start, end=end,
                              kind='split' if split else 'complete', source_sha256=page.source_sha256))
        rows = () if split else page.rows
        data = HEADER.pack(MAGIC, len(meta), len(rows)) + meta + b''.join(RECORD.pack(*row) for row in rows)
        return data + hashlib.sha256(data).digest()

    def read(self, start, end):
        path = self.path(start, end)
        with path.open('rb') as f:
            data = f.read(HEADER.size + 8192 + MAX_RECORDS*RECORD.size + 33)
        if len(data) < HEADER.size+32: raise ValueError('short page')
        body, check = data[:-32], data[-32:]
        if hashlib.sha256(body).digest() != check: raise ValueError('page checksum mismatch')
        magic, m, n = HEADER.unpack_from(body)
        if magic != MAGIC or not 0 < m <= 8192 or n > MAX_RECORDS or len(body) != HEADER.size+m+n*RECORD.size:
            raise ValueError('page format mismatch')
        meta = json.loads(body[HEADER.size:HEADER.size+m])
        if meta.get('stream') != self.identity or meta.get('start') != start or meta.get('end') != end:
            raise ValueError('page identity mismatch')
        kind = meta.get('kind')
        if kind not in ('split','complete') or (kind=='split' and (n or end-start < 2)):
            raise ValueError('invalid page kind')
        page = Page(tuple(RECORD.iter_unpack(body[HEADER.size+m:])), kind=='split', meta.get('source_sha256'))
        validate(page, start, end)
        return page

    def acquire(self, start, end, fetch, span=86400000):
        """Fetch deterministic base windows, bisect truncated responses.
        A provider-confirmed empty leaf is cached but not evidence of market closure.
        Resuming with the same base interval/span never refetches committed nodes.
        """
        bounds(start, end)
        if type(span) is not int or not 1 <= span <= MAX_SPAN: raise ValueError('invalid base span')
        stats = dict(requests=0, cached=0, split=0, leaves=0, empty=0, records=0)
        def visit(a,b):
            path = self.path(a,b)
            if path.exists():
                page = self.read(a,b); stats['cached'] += 1
            else:
                page = fetch(self.stream,a,b); stats['requests'] += 1
                validate(page,a,b)
                if page.has_more and b-a == 1: raise ValueError('truncation at one millisecond: cannot safely paginate')
                immutable(path,self.encode(a,b,page,page.has_more))
            if page.has_more:
                stats['split'] += 1; mid=a+(b-a)//2
                visit(a,mid); visit(mid,b)
            else:
                stats['leaves'] += 1; stats['records'] += len(page.rows); stats['empty'] += not page.rows
        for a in range(start,end,span): visit(a,min(a+span,end))
        return stats

    def replay(self, start, end, span=86400000):
        """Return records only when every required leaf is readable. Empty leaves remain explicit in audit."""
        bounds(start,end)
        if type(span) is not int or not 1 <= span <= MAX_SPAN: raise ValueError('invalid base span')
        def leaves(a,b):
            page=self.read(a,b)
            if page.has_more:
                m=a+(b-a)//2
                yield from leaves(a,m); yield from leaves(m,b)
            else: yield a,b,page
        # First pass verifies all nodes; second streams records. No partial success on a missing leaf.
        for a in range(start,end,span):
            for _ in leaves(a,min(a+span,end)): pass
        for a in range(start,end,span):
            for _,_,page in leaves(a,min(a+span,end)): yield from page.rows
