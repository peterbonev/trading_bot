"""Offline exact position/protection comparison against a locked recovered Session."""
from fractions import Fraction
from demo_position_reconciliation import need, pin, price, uint, inventory
from scoped_execution_journal import scope_pin


def reconcile(session, scope, expected, observed, trusted, now_ms, max_age_ms):
    """Pins are independently reviewed, including broker watermark mapping.

    expected is the reviewed protection roster, not inferred from observed.
    No account authentication, broker commands or tolerance for rounded entry.
    A successful comparison remains diagnostic only.
    """
    need(type(trusted) is dict and trusted==dict(expected=pin(expected),
         observed=pin(observed)), 'snapshot pins')
    need(uint(now_ms) and uint(max_age_ms) and max_age_ms<=60000, 'freshness policy')
    s=session.status();h=scope_pin(scope)
    need(s['scope_sha256']==h and session.store.scope==h and
         session.store.pending is None and session.store.committed==(s['head'],s['allocation_head']),
         'unresolved or mismatched journal heads')
    fields={'schema','environment','broker','account_alias','journal_id','scope_sha256',
            'journal_head','allocation_head','sequence','watermark','observed_ms','complete','positions'}
    for x,schema in ((expected,'TBPROTECTIONREVIEW01'),(observed,'TBEXECINVENTORY01')):
        need(type(x) is dict and set(x)==fields and x['schema']==schema and
             x['scope_sha256']==h and all(x[k]==scope[k] for k in ('environment','broker','account_alias','journal_id')) and
             x['journal_head']==s['head'] and x['allocation_head']==s['allocation_head'] and
             type(x['sequence']) is int and x['sequence']==s['sequence'] and x['complete'] is True and
             uint(x['watermark']) and uint(x['observed_ms']) and 0<=now_ms-x['observed_ms']<=max_age_ms,
             'scope, heads, completeness or freshness')
    need(expected['watermark']==observed['watermark'], 'broker watermark mismatch')
    # The reviewed expected roster includes independently retained SL/TP values.
    # It must first agree with the exact local execution/allocation state.
    a,b=inventory(expected['positions']),inventory(observed['positions']);local=s['positions']
    need(set(a)==set(local),'reviewed roster differs from local positions')
    for k,(symbol,side,qty,basis) in local.items():
        x=a[k]
        need(x[:2]==(symbol,side) and Fraction(x[2])==qty and
             Fraction(x[3])*qty==basis and x[4] is not None and x[5] is not None,
             'reviewed roster differs from exact local basis or missing protections')
    missing=sorted(a.keys()-b.keys());unexpected=sorted(b.keys()-a.keys())
    mismatch=sorted(k for k in a.keys()&b.keys() if a[k][:4]!=b[k][:4])
    protection=sorted(k for k in a.keys()&b.keys() if a[k][4:]!=b[k][4:])
    unprotected=sorted(k for k,v in b.items() if v[4] is None or v[5] is None)
    unresolved=s['unresolved'];matched=not (missing or unexpected or mismatch or protection or unprotected or unresolved)
    return dict(schema='TBEXECRECONCILIATION01',scope_sha256=h,heads=list(session.store.committed),
                sequence=s['sequence'],watermark=observed['watermark'],pins=trusted,
                missing=missing,unexpected=unexpected,mismatched=mismatch,protection_mismatched=protection,
                unprotected=unprotected,unresolved=unresolved,inventory_matches=matched,
                status='MATCH_DIAGNOSTIC_ONLY' if matched else 'HOLD_MISMATCH',
                source_authenticated=False,execution_qualified=False,order_authorized=False,production_qualified=False)
