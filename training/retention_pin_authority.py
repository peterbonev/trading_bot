"""Fresh independent authorization of diagnostic retention; no trading authority."""
import hashlib
import json
import re
import secrets
import time
from dataclasses import dataclass
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.exceptions import InvalidSignature

SCHEMA = 'TBRETENTIONAUTH01'
DOMAIN = b'TB retention authority v1\0'


def need(ok, message):
    if not ok:
        raise ValueError(message)


def pin(x):
    return type(x) is str and re.fullmatch('[0-9a-f]{64}', x) is not None


def canonical(x):
    return json.dumps(x, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('ascii')


def digest(x):
    return hashlib.sha256(x).hexdigest()


def record(scope, heads, generation, review, roster):
    need(pin(scope) and type(heads) in (tuple, list) and len(heads) == 2 and all(map(pin, heads)), 'scope/heads')
    need(type(generation) is int and 0 < generation < 2**64 and pin(review) and pin(roster), 'generation/pins')
    return dict(schema=SCHEMA, scope=scope, heads=list(heads), generation=generation,
                review_sha256=review, roster_sha256=roster)


def signing_bytes(row, challenge, purpose):
    need(pin(challenge) and purpose in ('retain', 'verify'), 'challenge/purpose')
    return DOMAIN + canonical(dict(record=row, challenge=challenge, purpose=purpose))


@dataclass(frozen=True)
class Floor:
    generation: int
    record_sha256: str


class Authority:
    """Client of a separately administered signer, not a local pin generator.

    fetch(scope, challenge, purpose) returns (current record, signature bytes).
    It must consult independent, rollback-protected current state, not echo
    untrusted inputs. Public key and floor must be independently provisioned.
    No cached grant or automatic fallback is accepted.
    """
    def __init__(self, public_key, trusted_key_pin, floor, fetch):
        need(type(public_key) is bytes and len(public_key) == 32 and pin(trusted_key_pin)
             and digest(public_key) == trusted_key_pin, 'authority key pin')
        need(type(floor) is Floor and type(floor.generation) is int and 0 < floor.generation < 2**64
             and pin(floor.record_sha256) and callable(fetch), 'independent floor/provider')
        self.key = Ed25519PublicKey.from_public_bytes(public_key)
        self.floor = floor
        self.fetch = fetch

    def authorize(self, session, review, roster, purpose):
        need(pin(review) and pin(roster) and purpose in ('retain', 'verify'), 'requested authorization')
        st = session.status()
        heads = (st['head'], st['allocation_head'])
        scope = session.store.scope
        need(not st['unresolved'] and tuple(session.store.committed) == heads, 'journal not settled')
        challenge = secrets.token_hex(32)
        started = time.monotonic()
        row, signature = self.fetch(scope, challenge, purpose)
        need(time.monotonic() - started <= 10, 'authority response expired')
        need(type(row) is dict and set(row) == {'schema','scope','heads','generation','review_sha256','roster_sha256'}, 'authority record shape')
        expected = record(scope, heads, row['generation'], review, roster)
        need(row == expected and type(row['heads']) is list, 'authority scope/checkpoint/pins')
        need(type(signature) is bytes and len(signature) == 64, 'authority signature format')
        try:
            self.key.verify(signature, signing_bytes(row, challenge, purpose))
        except InvalidSignature as exc:
            raise ValueError('authority signature/replay refused') from exc
        result = Floor(row['generation'], digest(canonical(row)))
        need(result == self.floor, 'authority rollback/fork or unprovisioned successor')
        after = session.status()
        need(not after['unresolved'] and (after['head'], after['allocation_head']) == heads
             and tuple(session.store.committed) == heads and session.store.scope == scope, 'journal changed during authorization')
        return result


def protected_retain(session, store, roster, roster_pin, members, review_pin, authority):
    from retained_multifill_replay import _retain_diagnostic
    need(type(authority) is Authority, 'independent authority required')
    before = authority.authorize(session, review_pin, roster_pin, 'retain')
    result = _retain_diagnostic(session, store, roster, roster_pin, members, review_pin)
    need(authority.authorize(session, review_pin, roster_pin, 'retain') == before, 'authority changed during retention')
    return result


def protected_verify(session, store, roster_pin, review_pin, authority):
    from retained_multifill_replay import _verify_diagnostic
    need(type(authority) is Authority, 'independent authority required')
    before = authority.authorize(session, review_pin, roster_pin, 'verify')
    result = _verify_diagnostic(session, store, roster_pin, review_pin)
    need(authority.authorize(session, review_pin, roster_pin, 'verify') == before, 'authority changed during verification')
    return result
