"""Open active generations from independently pinned retained descriptors."""
from active_protection_generation import Active,validate,lineage
from review_evidence_store import pin,need


def load_descriptor(store,trusted):
    d=store.load(trusted,'TBPROTECTIONGENERATION01');validate(d)
    if d['number']>1:
        m=store.load(d['migration_sha256'],'TBPROTECTIONMIGRATION01')
        r=store.load(m['review_sha256'],'TBPROTECTIONMIGRATIONREVIEW01')
        base=m['base'];b=dict(base,schema='TBPROTECTIONBIND02',migration_sha256=d['migration_sha256'])
        need(pin(b)==d['binding_sha256'] and base['scope_sha256']==d['scope_sha256'] and
             base['execution_heads']==d['execution_heads'] and base['sequence']==d['execution_sequence'] and
             base['account_pin']==d['account_pin'] and base['capture_epoch']==d['capture_epoch'] and
             base['initial_watermark']==d['watermark'] and r['old_protection_heads']==m['predecessor_heads'] and
             r['new_mapping']==base['mapping_sha256'] and r['new_roster']==base['roster_sha256'],'retained migration identity')
    return d


def open_active(store,path,trusted_current,*,trusted_successor=None,initialize=False,journal=None):
    """Never discover a trusted pin by enumerating the store or reading the pointer."""
    current=load_descriptor(store,trusted_current)
    successor=None if trusted_successor is None else load_descriptor(store,trusted_successor)
    if successor is not None:
        lineage(current,successor)
        m=store.load(successor['migration_sha256'],'TBPROTECTIONMIGRATION01')
        need(m['predecessor_binding_sha256']==current['binding_sha256'],'retained predecessor binding')
    return Active(path,current,trusted_current,successor=successor,trusted_successor=trusted_successor,initialize=initialize,journal=journal)
