"""Offline active protection-generation pointer; caller owns execution/protection locks."""
import hashlib,json
from external_execution_head import HeadStore


def need(ok,msg):
    if not ok:raise ValueError(msg)


def pin(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def digest(x):return type(x) is str and len(x)==64 and all(c in '0123456789abcdef' for c in x)


def positive(x):return type(x) is int and 0<x<2**64


def heads(x):return type(x) is list and len(x)==2 and all(map(digest,x))


def descriptor(journal,number,previous=None,migration=None):
    """Construct only from a locked journal at its initial, settled state."""
    b=journal.b;s=journal.status()
    need(s['sequence']==0 and not s['unresolved'] and s['watermark']==b['initial_watermark'] and
         journal.store.pending is None,'successor is not pristine')
    result=dict(schema='TBPROTECTIONGENERATION01',number=number,scope_sha256=b['scope_sha256'],
                account_pin=b['account_pin'],capture_epoch=b['capture_epoch'],execution_heads=b['execution_heads'],
                execution_sequence=b['sequence'],watermark=b['initial_watermark'],binding_sha256=pin(b),
                initial_heads=s['heads'],predecessor=None if previous is None else pin(previous),
                migration_sha256=None if migration is None else pin(migration),
                source_authenticated=False,order_authorized=False,production_qualified=False)
    validate(result)
    if previous is None:need(migration is None and b['schema']=='TBPROTECTIONBIND01','initial generation binding')
    else:
        lineage(previous,result)
        need(type(migration) is dict and migration['schema']=='TBPROTECTIONMIGRATION01' and
             b['schema']=='TBPROTECTIONBIND02' and b['migration_sha256']==pin(migration) and
             migration['predecessor_binding_sha256']==previous['binding_sha256'] and
             migration['base']=={**{k:v for k,v in b.items() if k!='migration_sha256'},'schema':'TBPROTECTIONBIND01'},
             'migration binding')
    return result


def validate(d):
    need(type(d) is dict and set(d)=={'schema','number','scope_sha256','account_pin','capture_epoch','execution_heads',
         'execution_sequence','watermark','binding_sha256','initial_heads','predecessor','migration_sha256',
         'source_authenticated','order_authorized','production_qualified'} and d['schema']=='TBPROTECTIONGENERATION01' and
         positive(d['number']) and positive(d['execution_sequence']) and positive(d['watermark']) and
         all(digest(d[k]) for k in ('scope_sha256','account_pin','binding_sha256')) and
         type(d['capture_epoch']) is str and 0<len(d['capture_epoch'])<=256 and
         heads(d['execution_heads']) and heads(d['initial_heads']) and
         all(d[k] is False for k in ('source_authenticated','order_authorized','production_qualified')),'generation descriptor')
    need((d['number']==1 and d['predecessor'] is None and d['migration_sha256'] is None) or
         (d['number']>1 and digest(d['predecessor']) and digest(d['migration_sha256'])),'generation ancestry')


def lineage(old,new):
    validate(old);validate(new)
    need(new['number']==old['number']+1 and new['predecessor']==pin(old) and
         all(old[k]==new[k] for k in ('scope_sha256','account_pin','capture_epoch')) and
         new['execution_sequence']>old['execution_sequence'] and new['watermark']>old['watermark'] and
         new['execution_heads']!=old['execution_heads'],'generation lineage')


def identity(d):
    validate(d);return pin(d),d['binding_sha256']


def check(journal,d,reviewed_heads,*,pristine=False):
    """Validate actual locked journal and execution checkpoint, not a cached report."""
    validate(d);b=journal.b;s=journal.status();e=journal.session.status()
    need(pin(b)==d['binding_sha256'] and b['scope_sha256']==d['scope_sha256'] and
         b['account_pin']==d['account_pin'] and b['capture_epoch']==d['capture_epoch'] and
         b['initial_watermark']==d['watermark'] and b.get('migration_sha256')==d['migration_sha256'] and
         e['scope_sha256']==d['scope_sha256'] and e['sequence']==d['execution_sequence'] and
         [e['head'],e['allocation_head']]==d['execution_heads']==b['execution_heads'] and
         not e['unresolved'] and not s['unresolved'] and journal.store.pending is None and
         journal.session.store.pending is None and list(journal.session.store.committed)==d['execution_heads'] and heads(reviewed_heads) and s['heads']==reviewed_heads and
         s['heads']==list(journal.store.committed),'generation checkpoint or protection heads')
    if pristine:need(s['sequence']==0 and s['watermark']==d['watermark'] and s['heads']==d['initial_heads'],'successor not pristine')
    return s


class Active:
    """External reviewed descriptors are mandatory on every open. Never auto-abort.

    Lock order: current execution Session, candidate protection Journal, Active.
    Caller must serialize generation maintenance and retain reviewed pins externally.
    The pointer identifies a generation, not every subsequent amendment head.
    """
    def __init__(self,path,current,trusted_current,*,successor=None,trusted_successor=None,initialize=False,journal=None):
        need(pin(current)==trusted_current,'current descriptor pin');validate(current)
        need((successor is None)==(trusted_successor is None),'successor pin required')
        self.current=json.loads(json.dumps(current));self.successor=None;self.old=identity(current);self.new=None
        if successor is not None:
            need(pin(successor)==trusted_successor,'successor descriptor pin');lineage(current,successor);self.new=identity(successor);self.successor=json.loads(json.dumps(successor))
        if initialize:
            need(current['number']==1 and successor is None and journal is not None,'initial generation only')
            check(journal,current,current['initial_heads'],pristine=True)
        self.store=HeadStore(path,current['scope_sha256'],initialize=self.old if initialize else None)
        try:
            a,p=self.store.committed,self.store.pending
            need((a==self.old and (p is None or self.new is not None and p==self.new)) or
                 (self.new is not None and a==self.new and p is None),'unreviewed active generation')
        except BaseException:self.store.close();raise
    def __enter__(self):return self
    def __exit__(self,*args):self.store.close()
    def status(self):
        self.store.ready();return dict(active=self.store.committed[0],pending=None if self.store.pending is None else self.store.pending[0],
             status='HOLD_PENDING_GENERATION' if self.store.pending else 'POINTER_ONLY',order_authorized=False,production_qualified=False)
    def activate(self,journal):
        """Reopen with same reviewed pair after interruption; exact new journal only."""
        self.store.ready();need(self.new is not None,'no reviewed successor')
        check(journal,self.successor,self.successor['initial_heads'],pristine=True)
        if self.store.committed==self.new:
            need(self.store.pending is None,'unexpected pending state');return self.status()
        need(self.store.committed==self.old,'wrong predecessor')
        if self.store.pending is None:self.store.prepare(self.old,self.new)
        need(self.store.pending==self.new,'wrong prepared successor')
        check(journal,self.successor,self.successor['initial_heads'],pristine=True)
        self.store.resolve(self.old,self.new,appended=True)
        return self.status()
    def reconcile(self,journal,reviewed_heads):
        self.store.ready();need(self.store.pending is None,'pending generation HOLD')
        d=self.current if self.store.committed==self.old else self.successor
        need(d is not None and identity(d)==self.store.committed,'active descriptor mismatch')
        s=check(journal,d,reviewed_heads)
        return dict(schema='TBACTIVEPROTECTIONREVIEW01',generation_sha256=pin(d),protection_heads=s['heads'],
                    execution_heads=d['execution_heads'],status='MATCH_DIAGNOSTIC_ONLY',source_authenticated=False,
                    execution_qualified=False,order_authorized=False,production_qualified=False)
