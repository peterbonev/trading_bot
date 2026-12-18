"""Immutable binary roster and separately administered generation authority.

The authority must reside outside the evidence-store rollback domain. A trusted
floor supplied by the caller is mandatory. Local files cannot authenticate it.
"""
import fcntl
import hashlib
import json
import os
import re
import stat

MAX = 64*1024*1024
ZERO = '0'*64


def need(ok, msg):
    if not ok: raise ValueError(msg)


def digest(raw): return hashlib.sha256(raw).hexdigest()


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def ispin(value): return type(value) is str and re.fullmatch('[0-9a-f]{64}', value) is not None


class Store:
    def __init__(self, path):
        self.fd = os.open(path, os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    def __enter__(self): return self
    def __exit__(self, *args): os.close(self.fd)
    def _read(self, name, sync=False):
        fd = os.open(name, os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK, dir_fd=self.fd)
        with os.fdopen(fd, 'rb') as f:
            need(stat.S_ISREG(os.fstat(f.fileno()).st_mode), 'not regular')
            raw = f.read(MAX+1); need(len(raw) <= MAX, 'size limit')
            if sync: os.fsync(f.fileno())
            return raw
    def _publish(self, name, raw):
        need(type(raw) is bytes and len(raw) <= MAX, 'artifact size/type')
        tmp = '.artifact-'+os.urandom(16).hex()
        fd = os.open(tmp, os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW, 0o600, dir_fd=self.fd)
        try:
            with os.fdopen(fd, 'wb') as f:
                f.write(raw); f.flush(); os.fsync(f.fileno())
            try: os.link(tmp, name, src_dir_fd=self.fd, dst_dir_fd=self.fd, follow_symlinks=False)
            except FileExistsError: need(self._read(name, True) == raw, 'immutable conflict')
        finally:
            os.unlink(tmp, dir_fd=self.fd)
        os.fsync(self.fd)
    def retain(self, roster, trusted, artifacts):
        self.validate(roster, trusted)
        need(type(artifacts) is dict and set(artifacts) == {r['name'] for r in roster['members']}, 'incomplete artifacts')
        for r in roster['members']:
            raw = artifacts[r['name']]
            need(type(raw) is bytes and len(raw) == r['size'] and digest(raw) == r['sha256'], 'artifact pin/size')
        for r in roster['members']: self._publish(r['sha256']+'.bin', artifacts[r['name']])
        self._publish(trusted+'.roster', canonical(roster))
        return self.load(trusted)
    @staticmethod
    def validate(roster, trusted):
        need(ispin(trusted) and type(roster) is dict and set(roster) == {'schema','members'} and
             roster['schema'] == 'TBARTIFACTROSTER01' and digest(canonical(roster)) == trusted, 'roster pin/schema')
        rows = roster['members']; names = set(); total = 0
        need(type(rows) is list and 0 < len(rows) <= 4096, 'roster count')
        for r in rows:
            need(type(r) is dict and set(r) == {'name','size','sha256'} and type(r['name']) is str and
                 re.fullmatch(r'[A-Za-z0-9_.-]{1,128}',r['name']) and r['name'] not in names and
                 type(r['size']) is int and 0 <= r['size'] <= MAX and ispin(r['sha256']), 'member identity')
            names.add(r['name']); total += r['size']
        need(total <= MAX, 'roster budget')
    def load(self, trusted, durable=False):
        need(ispin(trusted), 'roster pin')
        raw = self._read(trusted+'.roster', durable); roster = json.loads(raw)
        self.validate(roster, trusted); need(raw == canonical(roster), 'noncanonical roster')
        result = {}
        for r in roster['members']:
            raw = self._read(r['sha256']+'.bin', durable)
            need(len(raw) == r['size'] and digest(raw) == r['sha256'], 'retained artifact mismatch')
            result[r['name']] = raw
        if durable: os.fsync(self.fd)
        return result


class Authority(Store):
    """One writer lock per independent authority directory; immutable pin chain."""
    def _lock(self):
        fd = os.open('.authority-lock', os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW|os.O_NONBLOCK, 0o600, dir_fd=self.fd)
        try:
            need(stat.S_ISREG(os.fstat(fd).st_mode), 'lock type')
            fcntl.flock(fd, fcntl.LOCK_EX)
            return fd
        except BaseException:
            os.close(fd); raise
    def _scan(self, scope, floor):
        need(ispin(scope) and type(floor) is tuple and len(floor) == 2 and
             type(floor[0]) is int and 0 <= floor[0] < 2**64 and ispin(floor[1]), 'trusted floor')
        if floor[0] == 0: need(floor[1] == ZERO, 'genesis floor')
        prefix = scope+'.'; names = sorted(n for n in os.listdir(self.fd) if n.startswith(prefix))
        need(len(names) <= 100000, 'generation budget')
        previous = ZERO; floor_seen = floor == (0,ZERO)
        for i,name in enumerate(names,1):
            need(name == prefix+f'{i:020d}.pin', 'generation gap')
            raw = self._read(name); row = json.loads(raw)
            need(type(row) is dict and set(row) == {'schema','scope','generation','previous','roster'} and
                 row['schema'] == 'TBGENERATIONPIN01' and row['scope'] == scope and
                 type(row['generation']) is int and row['generation'] == i and row['previous'] == previous and
                 ispin(row['roster']) and raw == canonical(row), 'generation chain')
            previous = digest(raw)
            if floor == (i,previous): floor_seen = True
        need(floor_seen, 'rollback or divergent trusted floor')
        return len(names), previous
    def current(self, scope, floor):
        lock = self._lock()
        try:
            current = self._scan(scope, floor); os.fsync(self.fd)
            return current
        finally: os.close(lock)
    def resolve(self, scope, floor, evidence):
        """Return the latest pinned roster and verified artifacts, never fallback."""
        need(isinstance(evidence, Store) and not os.path.samestat(os.fstat(evidence.fd), os.fstat(self.fd)), 'authority must be separate directory')
        lock = self._lock()
        try:
            anchor = self._scan(scope, floor); need(anchor[0] > 0, 'no active generation')
            raw = self._read(scope+'.'+f'{anchor[0]:020d}.pin', True)
            need(digest(raw) == anchor[1], 'generation changed')
            roster = json.loads(raw)['roster']; artifacts = evidence.load(roster, durable=True)
            os.fsync(self.fd)
            return anchor, roster, artifacts
        finally: os.close(lock)
    def advance(self, scope, expected, roster_pin, evidence):
        need(ispin(roster_pin), 'roster pin')
        need(isinstance(evidence, Store) and not os.path.samestat(os.fstat(evidence.fd), os.fstat(self.fd)), 'authority must be separate directory')
        evidence.load(roster_pin, durable=True)
        lock = self._lock()
        try:
            current = self._scan(scope, expected); need(current == expected, 'stale generation')
            generation = current[0]+1
            need(generation <= 100000, 'generation budget')
            row = dict(schema='TBGENERATIONPIN01',scope=scope,generation=generation,previous=current[1],roster=roster_pin)
            raw = canonical(row); self._publish(scope+'.'+f'{generation:020d}.pin', raw)
            return generation,digest(raw)
        finally: os.close(lock)
