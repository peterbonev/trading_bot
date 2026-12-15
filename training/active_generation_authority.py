"""Offline authority-first protection activation; mismatched stores always HOLD.

All callers must serialize maintenance via Active's pointer lock. The authority
is dedicated to this protocol, and its floor is independently protected. Direct
writers to either store are outside the trust model. No trading authorization.
"""
from contextlib import contextmanager
from active_protection_generation import check, pin, need
from retained_protection_generation import open_active, load_descriptor
from retained_artifact_roster import canonical, digest, ZERO


def _members(store, d):
    result = {'descriptor': canonical(d)}
    if d['number'] > 1:
        m = store.load(d['migration_sha256'], 'TBPROTECTIONMIGRATION01')
        r = store.load(m['review_sha256'], 'TBPROTECTIONMIGRATIONREVIEW01')
        result.update(migration=canonical(m), migration_review=canonical(r))
    return result


def roster_for(store, trusted_descriptor):
    d = load_descriptor(store, trusted_descriptor)
    members = _members(store, d)
    roster = dict(schema='TBARTIFACTROSTER01', members=[
        dict(name=name, size=len(raw), sha256=digest(raw))
        for name, raw in sorted(members.items())])
    return roster, digest(canonical(roster)), members


def _match(store, descriptor, roster_pin, artifacts):
    _, expected, members = roster_for(store, pin(descriptor))
    need(expected == roster_pin and artifacts == members, 'generation roster mismatch')


def _verify(store, evidence, descriptor, roster_pin):
    # Preflight only. The authority's resolve/advance owns durability barriers.
    _match(store, descriptor, roster_pin, evidence.load(roster_pin))


def _latest(store, evidence, authority, descriptor, floor, roster_pin):
    anchor, actual_pin, artifacts = authority.resolve(descriptor['scope_sha256'], floor, evidence)
    need(anchor[0] == descriptor['number'] and actual_pin == roster_pin,
         'authority generation mismatch')
    _match(store, descriptor, roster_pin, artifacts)
    return anchor


def bootstrap(store, evidence, authority, path, trusted, roster_pin, journal):
    """Bind an existing pristine generation-1 pointer to a genesis authority.

    This is explicit enrollment, not recovery of a previously enrolled authority.
    Caller must independently authorize genesis; a lost authority is not genesis.
    """
    with open_active(store, path, trusted) as active:
        d = active.current
        need(d['number'] == 1 and active.status()['pending'] is None, 'genesis pointer')
        check(journal, d, d['initial_heads'], pristine=True)
        _verify(store, evidence, d, roster_pin)
        scope = d['scope_sha256']; floor = (0, ZERO)
        current = authority.current(scope, floor)
        if current == floor:
            current = authority.advance(scope, floor, roster_pin, evidence)
        need(_latest(store, evidence, authority, d, current, roster_pin) == current, 'genesis authority')
        return current


@contextmanager
def open_verified(store, evidence, authority, path, trusted, roster_pin, floor):
    """Hold pointer lock across reconciliation; never accept an older pointer."""
    with open_active(store, path, trusted) as active:
        need(active.status()['pending'] is None, 'pending generation HOLD')
        anchor = _latest(store, evidence, authority, active.current, floor, roster_pin)
        yield active, anchor


def activate(store, evidence, authority, path, trusted_old, trusted_new,
             old_roster, new_roster, floor, journal):
    """Publish authority first, then pointer, retrying only exact reviewed pair.

    A crash between publications leaves normal open in HOLD. Retry requires
    the independently reviewed successor, predecessor and both retained rosters.
    """
    with open_active(store, path, trusted_old, trusted_successor=trusted_new) as active:
        old, new = active.current, active.successor
        scope = old['scope_sha256']
        need(floor[0] in (old['number'], new['number']), 'transition floor generation')
        check(journal, new, new['initial_heads'], pristine=True)
        _verify(store, evidence, old, old_roster)
        _verify(store, evidence, new, new_roster)
        anchor, rp, _ = authority.resolve(scope, floor, evidence)
        state = active.status()
        if anchor[0] == old['number']:
            need(rp == old_roster and state['active'] == trusted_old and state['pending'] is None,
                 'pointer ahead of authority HOLD')
            anchor = authority.advance(scope, anchor, new_roster, evidence)
        else:
            need(anchor[0] == new['number'] and rp == new_roster, 'unreviewed authority successor')
        need(_latest(store, evidence, authority, new, anchor, new_roster) == anchor,
             'authority changed')
        state = active.activate(journal)
        need(state['active'] == trusted_new and state['pending'] is None, 'pointer activation incomplete')
        need(_latest(store, evidence, authority, new, anchor, new_roster) == anchor,
             'authority changed after activation')
        return anchor
