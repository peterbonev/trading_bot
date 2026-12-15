"""Recover exactly reviewed successor artifacts; never recreate an active generation."""
import fcntl,os,stat
from pathlib import Path
from demo_execution_journal import canonical, LIMIT
from demo_position_reconciliation import need,pin
from durable_protection_journal import binding,genesis,create
from protection_checkpoint_migration import initialize,publish_transition,load_transition
from external_execution_head import HeadStore,Session
from active_protection_generation import Active,lineage


def sync_directory(path):
    fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)


def ensure_transition(path,migration,trusted):
    """Existing complete bytes must be re-synced after an interrupted publish."""
    path=Path(path)
    if not os.path.lexists(path):publish_transition(path,migration,trusted)
    else:
        need(load_transition(path,trusted)==migration,'transition mismatch')
        fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        try:os.fsync(fd)
        finally:os.close(fd)
        sync_directory(path.parent)
    return load_transition(path,trusted)


def planned_successor(base,roster,migration,trusted,previous):
    b,_,_=initialize(base,roster,migration,trusted)
    need(migration['predecessor_binding_sha256']==previous['binding_sha256'],'predecessor binding')
    d=dict(schema='TBPROTECTIONGENERATION01',number=previous['number']+1,scope_sha256=b['scope_sha256'],
           account_pin=b['account_pin'],capture_epoch=b['capture_epoch'],execution_heads=b['execution_heads'],
           execution_sequence=b['sequence'],watermark=b['initial_watermark'],binding_sha256=pin(b),
           initial_heads=list(genesis(b)),predecessor=pin(previous),migration_sha256=trusted,
           source_authenticated=False,order_authorized=False,production_qualified=False)
    lineage(previous,d);return d


def ensure_successor(path,head_path,active_path,session,watermark,trusted_watermark,roster,trusted_roster,
                     migration,trusted_migration,previous,trusted_previous,successor,trusted_successor):
    """Under the current execution lock, recover only a pristine inactive baseline.

    A missing journal with an existing head, partial header, extra record or
    non-genesis head is HOLD. No truncation, overwrite, or automatic fallback.
    Caller independently retains reviewed migration and source artifacts.
    """
    need(isinstance(session,Session),'actual execution session required')
    base=binding(session,watermark,trusted_watermark,roster,trusted_roster)
    need(planned_successor(base,roster,migration,trusted_migration,previous)==successor,'successor review mismatch')
    b,_,_=initialize(base,roster,migration,trusted_migration)
    need(not session.status()['unresolved'] and session.store.pending is None,'unsettled execution')
    expected=genesis(b);raw=canonical(b)+b'\n';need(len(raw)<=2*LIMIT,'baseline size')
    path,head_path,active_path=map(Path,(path,head_path,active_path))
    need(len({p.resolve() for p in (path,head_path,active_path)})==3,'same paths')
    # No other conforming writer may change the generation while this actual
    # execution Session is locked. Release pointer lock before journal lock.
    with Active(active_path,previous,trusted_previous,successor=successor,trusted_successor=trusted_successor) as a:
        need(a.status()['active']==trusted_previous,'successor already active; never recreate')
    if not os.path.lexists(path):
        need(not os.path.lexists(head_path),'head without journal')
        create(path,head_path,b)
    else:
        fd=os.open(path,os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK)
        with os.fdopen(fd,'r+b',buffering=0) as f:
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            need(stat.S_ISREG(os.fstat(fd).st_mode) and f.read(len(raw)+1)==raw,'not an exact pristine baseline')
            os.fsync(fd);sync_directory(path.parent)
            with HeadStore(head_path,expected[0],initialize=None if os.path.lexists(head_path) else expected) as h:
                need(h.committed==expected and h.pending is None,'successor head not pristine')
    return b,expected
