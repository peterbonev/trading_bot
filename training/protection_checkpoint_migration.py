"""Offline migration between exact execution checkpoints; reviewed evidence only."""
import json, os, stat
from pathlib import Path
from types import SimpleNamespace
from demo_execution_journal import canonical
from demo_position_reconciliation import need, pin, price, uint
from scoped_execution_journal import head_valid
from combined_execution_journal import genesis, proposed
from incremental_position_allocation import Cursor
from broker_execution_watermark import verify


def _historical(scope, rows):
    """Replay the immutable prefix, not a caller-supplied position inventory."""
    c=Cursor(scope);heads=genesis(scope);scope_hash=heads[0]
    for row in rows:
        event,alloc=row['event'],row['allocations']
        nxt,_,receipt=proposed(scope_hash,heads,event,alloc)
        c.advance(event,receipt,alloc,nxt[1]);heads=nxt
    status=c.status(*heads)
    return SimpleNamespace(status=lambda:status,store=SimpleNamespace(committed=heads,pending=None))


def plan(session,scope,old_manifest,new_manifest,old_roster,new_roster,old_paths,review,trusted_review,
         *,old_migration=None,trusted_old_migration=None):
    """Read and validate the old journal at its replayed prefix; create no files.

    Call under the current execution Session lock. Retain the returned transition
    and independently reviewed digest before creating the successor journal.
    Caller must independently review all source/protection evidence, including
    any amendment-free interval between checkpoints.
    """
    from durable_protection_journal import Journal,binding
    need(type(review) is dict and pin(review)==trusted_review and
         set(review)=={'schema','old_mapping','new_mapping','old_roster','new_roster','old_protection_heads',
                      'old_migration','interval_evidence_sha256','interval_reviewed'} and
         review['schema']=='TBPROTECTIONMIGRATIONREVIEW01' and review['interval_reviewed'] is True and
         head_valid(review['interval_evidence_sha256']), 'migration review')
    for key,value in (('old_mapping',old_manifest),('new_mapping',new_manifest),('old_roster',old_roster),('new_roster',new_roster)):
        need(pin(value)==review[key],'migration input pin: '+key)
    need(review['old_migration']==trusted_old_migration and
         (old_migration is None)==(trusted_old_migration is None),'predecessor migration pin')
    n=len(old_manifest['rows']);rows=new_manifest['rows']
    need(n<len(rows) and pin(rows[:n])==pin(old_manifest['rows']),'source history not a strict extension')
    old=_historical(scope,old_manifest['rows'])
    ow=verify(old,scope,old_manifest,review['old_mapping']);nw=verify(session,scope,new_manifest,review['new_mapping'])
    need(all(ow[k]==nw[k] for k in ('scope_sha256','profile','account_pin','capture_epoch')) and
         not old.status()['unresolved'] and not session.status()['unresolved'],'unresolved execution or changed source identity')
    with Journal(*old_paths,old,ow,pin(ow),old_roster,review['old_roster'],migration=old_migration,
                 trusted_migration=trusted_old_migration,expected_heads=tuple(review['old_protection_heads'])) as j:
        st=j.status();need(not st['unresolved'],'unresolved predecessor amendment')
        need(rows[n]['source']['ordinal']>st['watermark'] and nw['watermark']>st['watermark'],'execution overlaps prior protection watermark')
        base=binding(session,nw,pin(nw),new_roster,review['new_roster'])
        previous=st['positions'];current=session.status()['positions'];oldpos=old.status()['positions']
        need(set(previous)==set(oldpos),'old protection inventory')
        states=[]
        for r in sorted(new_roster,key=lambda x:x['position_id']):
            pid=r['position_id'];rev=0
            if pid in previous:
                sl,tp,rev=previous[pid]
                need(current[pid][:2]==oldpos[pid][:2] and tuple(map(price,(sl,tp)))==tuple(map(price,(r['sl'],r['tp']))),
                     'surviving protection changed without confirmation')
            states.append(dict(position_id=pid,revision=rev))
        return dict(schema='TBPROTECTIONMIGRATION01',base=base,predecessor_binding_sha256=pin(j.b),
                    predecessor_heads=st['heads'],predecessor_watermark=st['watermark'],
                    review_sha256=trusted_review,revisions=states,used_amend_ids=sorted(j.ledger.used),
                    source_authenticated=False,order_authorized=False,production_qualified=False)


def initialize(base,roster,migration,trusted):
    """Return the versioned binding and inherited revision/identity state."""
    need(type(migration) is dict and pin(migration)==trusted and migration['schema']=='TBPROTECTIONMIGRATION01' and
         migration['base']==base and all(migration[k] is False for k in ('source_authenticated','order_authorized','production_qualified')),
         'migration binding')
    need(head_valid(migration['predecessor_binding_sha256']) and head_valid(migration['review_sha256']) and
         type(migration['predecessor_heads']) is list and len(migration['predecessor_heads'])==2 and all(map(head_valid,migration['predecessor_heads'])) and
         uint(migration['predecessor_watermark']) and migration['predecessor_watermark']<base['initial_watermark'],'migration ancestry')
    rows=migration['revisions'];need(type(rows) is list,'migration revisions');rev={}
    for x in rows:
        need(type(x) is dict and set(x)=={'position_id','revision'} and uint(x['position_id']) and x['position_id'] not in rev and
             type(x['revision']) is int and 0<=x['revision']<2**64,'migration revision');rev[x['position_id']]=x['revision']
    need(set(rev)=={x['position_id'] for x in roster},'migration inventory')
    used=migration['used_amend_ids'];need(type(used) is list and all(map(uint,used)) and used==sorted(set(used)),'migration amendment IDs')
    return dict(base,schema='TBPROTECTIONBIND02',migration_sha256=trusted),rev,set(used)


TRANSITION_LIMIT=64*1024*1024


def publish_transition(path,migration,trusted):
    """Exclusive durable artifact creation; no successor head is modified."""
    need(type(migration) is dict and pin(migration)==trusted and migration.get('schema')=='TBPROTECTIONMIGRATION01','transition pin')
    raw=canonical(migration)+b'\n';need(len(raw)<=TRANSITION_LIMIT,'transition size')
    path=Path(path)
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'wb',buffering=0) as f:
        need(f.write(raw)==len(raw),'short transition write');os.fsync(f.fileno())
    fd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)


def load_transition(path,trusted):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,'rb') as f:
        need(stat.S_ISREG(os.fstat(f.fileno()).st_mode),'transition file type')
        raw=f.read(TRANSITION_LIMIT+1)
    need(len(raw)<=TRANSITION_LIMIT,'transition size')
    obj=json.loads(raw);need(type(obj) is dict and raw==canonical(obj)+b'\n' and pin(obj)==trusted and
                            obj.get('schema')=='TBPROTECTIONMIGRATION01','transition wire or pin')
    return obj
