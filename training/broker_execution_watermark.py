"""Offline reviewed source-to-execution mapping; no broker or order API."""
from demo_position_reconciliation import need, pin, uint
from scoped_execution_journal import scope_pin, head_valid
from combined_execution_journal import genesis, proposed

# These are normalized REVIEW profiles, not claims that a broker exposes a
# global event counter. Native identifiers are opaque and account scoped.
PROFILES={'ctrader':('CTRADER_EXECUTION_CAPTURE01','ctidTraderAccountId'),
          'jforex':('JFOREX_EXECUTION_CAPTURE01','accountId')}


def opaque(x):
    return type(x) is str and 0<len(x)<=256 and x.strip()==x


def verify(session,scope,manifest,trusted):
    need(type(manifest) is dict and pin(manifest)==trusted,'independent mapping pin')
    need(set(manifest)=={'schema','profile','scope_sha256','native_account','capture_epoch','snapshot_evidence_sha256',
                         'complete_reviewed','watermark','rows','heads'},'mapping fields')
    profile=manifest['profile'];need(type(profile) is str and profile in PROFILES,'capture profile')
    schema,account_key=PROFILES[profile];account=manifest['native_account'];h=scope_pin(scope)
    need(manifest['schema']==schema and manifest['scope_sha256']==h and
         type(account) is dict and set(account)=={account_key} and opaque(account[account_key]) and
         opaque(manifest['capture_epoch']) and head_valid(manifest['snapshot_evidence_sha256']) and
         manifest['complete_reviewed'] is True,'mapping scope/review')
    s=session.status();need(s['scope_sha256']==h and session.store.pending is None and
         manifest['heads']==[s['head'],s['allocation_head']],'journal scope/heads')
    rows=manifest['rows'];need(type(rows) is list and len(rows)==s['sequence'] and
         uint(manifest['watermark']),'mapping sequence/watermark')
    heads=genesis(scope);last=0;orders={};native_orders={};fills=set()
    for i,row in enumerate(rows,1):
        need(type(row) is dict and set(row)=={'event','allocations','source'},'mapping row')
        e,a,z=row['event'],row['allocations'],row['source']
        need(type(e) is dict and e['seq']==i and type(a) is list and type(z) is dict and
             set(z)=={'origin','ordinal','evidence_sha256','native_order','native_fill'},'source fields')
        k,oid=e['kind'],e['order_id'];o,f=z['native_order'],z['native_fill'];n=z['ordinal']
        need(uint(n) and last<n<=manifest['watermark'] and head_valid(z['evidence_sha256']),'capture ordering/evidence');last=n
        if k in ('INTENT','ACK_UNKNOWN'):
            need(z['origin']=='LOCAL' and o is None and f is None,'local source semantics')
        else:
            need(z['origin']=='BROKER' and (opaque(o) or k=='ACK_REJECT' and o is None),'broker order identity')
            if o is not None:
                need(orders.get(oid,o)==o and native_orders.get(o,oid)==oid,'native order alias')
                orders[oid]=o;native_orders[o]=oid
            if k=='FILL':
                need(opaque(f) and f not in fills,'native fill identity');fills.add(f)
            else:need(f is None,'unexpected native fill')
        heads=proposed(h,heads,e,a)[0]
    need(heads==session.store.committed and last<=manifest['watermark'],'mapped chain mismatch')
    return dict(schema='TBBROKERWATERMARKREVIEW01',scope_sha256=h,profile=profile,
                account_pin=pin(account),capture_epoch=manifest['capture_epoch'],
                sequence=s['sequence'],heads=list(heads),watermark=manifest['watermark'],
                mapping_sha256=trusted,snapshot_evidence_sha256=manifest['snapshot_evidence_sha256'],
                source_authenticated=False,execution_qualified=False,order_authorized=False,production_qualified=False)
