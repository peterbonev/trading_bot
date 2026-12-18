"""Retain diagnostic replay evidence against an exact locked execution checkpoint."""
import json
from multifill_replay_review import compare
from retained_artifact_roster import Store, canonical, digest, need, ispin

JSON_FIELDS = ('scope','mapping','evidence','attribution_request','corpus','candidate','segment_review','request')
BINARY_FIELDS = ('config','executable','segment','raw')
NAMES = {k+'.json' for k in JSON_FIELDS} | {k+'.bin' for k in BINARY_FIELDS} | {'result.json'}


def _review(session, members, trusted_review):
    need(ispin(trusted_review) and set(members) == NAMES, 'review pin or inventory')
    values = {}
    for key in JSON_FIELDS:
        raw = members[key+'.json']; value = json.loads(raw)
        need(canonical(value) == raw, 'noncanonical review: '+key)
        values[key] = value
    for key in BINARY_FIELDS:
        values[key] = members[key+'.bin']
    result = compare(session, **values, trusted=trusted_review)
    need(canonical(result) == members['result.json'], 'retained result mismatch')
    return result


def prepare(session, inputs, trusted_review):
    """Propose a roster, never independently authorize its own pin."""
    need(type(inputs) is dict and set(inputs) == set(JSON_FIELDS+BINARY_FIELDS), 'review input inventory')
    members = {k+'.json':canonical(inputs[k]) for k in JSON_FIELDS}
    for key in BINARY_FIELDS:
        need(type(inputs[key]) is bytes, 'binary evidence')
        members[key+'.bin'] = inputs[key]
    result = compare(session, **inputs, trusted=trusted_review)
    members['result.json'] = canonical(result)
    _review(session, members, trusted_review)
    roster = dict(schema='TBARTIFACTROSTER01', members=[dict(name=k,size=len(v),sha256=digest(v)) for k,v in sorted(members.items())])
    proposed = digest(canonical(roster)); Store.validate(roster, proposed)
    return roster, proposed, members


def _retain_diagnostic(session, store, roster, trusted_roster, members, trusted_review):
    """Publish only after a separately reviewed roster and semantic verification."""
    Store.validate(roster, trusted_roster)
    _review(session, members, trusted_review)
    store.retain(roster, trusted_roster, members)
    return _verify_diagnostic(session, store, trusted_roster, trusted_review)


def _verify_diagnostic(session, store, trusted_roster, trusted_review):
    """Recheck retained bytes against the current locked execution journal.

    Does not execute retained binaries or restore a journal from evidence.
    Caller must independently protect both pins and the execution checkpoint.
    """
    result = _review(session, store.load(trusted_roster,durable=True), trusted_review)
    return dict(schema='TBRETAINEDMULTIFILL01',roster_sha256=trusted_roster,review_sha256=trusted_review,
                status='RETAINED_DIAGNOSTIC_ONLY',result=result,source_authenticated=False,
                native_execution_authenticated=False,execution_qualified=False,training_qualified=False,
                order_authorized=False,production_qualified=False)


def retain(session, store, roster, trusted_roster, members, trusted_review, *, authority):
    """Public retention entry point: independent current authority is mandatory."""
    from retention_pin_authority import protected_retain
    return protected_retain(session, store, roster, trusted_roster, members, trusted_review, authority)


def verify(session, store, trusted_roster, trusted_review, *, authority):
    """Public verification entry point: no cached or self-issued authorization."""
    from retention_pin_authority import protected_verify
    return protected_verify(session, store, trusted_roster, trusted_review, authority)
