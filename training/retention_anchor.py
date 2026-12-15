"""Development-only exact-record monotonic anchor; no TPM provisioning."""
from dataclasses import dataclass
from hashlib import sha256
import hmac
import subprocess

DOMAIN = b'TBRETENTIONANCHOR01\x00'


def need(ok, message):
    if not ok:
        raise ValueError(message)


def digest32(value):
    need(type(value) is bytes and len(value) == 32, 'expected 32-byte digest')
    return value


@dataclass(frozen=True)
class Entry:
    scope: bytes
    generation: int
    record_digest: bytes
    previous: bytes

    def payload(self):
        need(type(self.generation) is int and 0 < self.generation < 2**64, 'generation')
        return sha256(DOMAIN + digest32(self.scope) + self.generation.to_bytes(8, 'big')
                      + digest32(self.record_digest)).digest()

    def head(self):
        return sha256(digest32(self.previous) + self.payload()).digest()


def verify(anchor, entry):
    need(hmac.compare_digest(digest32(anchor.read()), entry.head()), 'anchor mismatch HOLD')
    return entry


def advance(anchor, old, new, load, publish, hook=lambda _: None):
    """Caller holds exclusive reviewer lock; publish must be durable and atomic.

    old/new are independently reviewed entries, not recovered from untrusted input.
    No genesis, reset, auto-enrollment, or fallback on ambiguous transport errors.
    """
    need(old.scope == new.scope and new.generation == old.generation + 1, 'sequence/scope')
    need(new.previous == old.head(), 'predecessor commitment')
    before, after = old.head(), new.head()
    current = load()
    observed = digest32(anchor.read())
    if observed == before:
        need(current == old, 'local predecessor mismatch')
        hook('before_extend')
        anchor.extend(new.payload())  # never automatically retry a failed write
        hook('after_extend')
        need(digest32(anchor.read()) == after, 'unexpected extend result HOLD')
    else:
        need(observed == after and current in (old, new), 'unreviewed or rolled back state HOLD')
    hook('before_publish')
    publish(new)
    hook('after_publish')
    need(load() == new, 'publication mismatch HOLD')
    return verify(anchor, new)


class TPMTools:
    """Candidate transport for a separately provisioned SHA-256 NV extend index.

    Trust requires independent device/index attestation and exclusive authorized
    writer. This class neither establishes those guarantees nor provisions keys.
    Auth arguments are protected session/file references, not literal passwords.
    """
    def __init__(self, index, read_auth, write_auth=None, *, runner=subprocess.run):
        need(type(index) is int and 0x01000000 <= index <= 0x01ffffff, 'NV handle')
        for auth in (read_auth, write_auth):
            if auth is not None:
                need(type(auth) is str and (auth.startswith('file:/') or auth.startswith('session:/')),
                     'absolute auth file or session required')
        need(read_auth is not None, 'read authorization required')
        self.index = hex(index)
        self.read_auth, self.write_auth = read_auth, write_auth
        self.runner = runner

    def _call(self, tool, auth, args, data=None):
        need(auth is not None, 'read-only transport')
        p = self.runner(['/usr/bin/' + tool, '-T', 'device:/dev/tpmrm0', '-C', self.index,
                         '-P', auth, *args, self.index], input=data, capture_output=True,
                        timeout=15, check=False, env={'PATH': '/usr/bin:/bin', 'LC_ALL': 'C'})
        need(p.returncode == 0, 'TPM operation failed; outcome may be ambiguous HOLD')
        return p.stdout

    def read(self):
        return digest32(self._call('tpm2_nvread', self.read_auth, ['-s', '32']))

    def extend(self, payload):
        self._call('tpm2_nvextend', self.write_auth, ['-i', '-'], digest32(payload))
