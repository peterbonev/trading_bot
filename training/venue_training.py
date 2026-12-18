"""Offline market-maker training campaign and immutable artifact contract.

A trainer adapter must actually create fresh model/optimizer/RNG state and
enforce the scoped train/calibration input. This coordinator cannot prove
that a callback obeys its contract. No production activation authority.
"""
from dataclasses import dataclass, asdict
from hashlib import sha256
import json
import math
from pathlib import Path
import re

ROLES=('normalizer','experts','aggregator','entry_consultant',
       'position_consultant','router','calibration')
TOKEN=re.compile(r'[a-z0-9][a-z0-9_-]{0,63}\Z')

def require(ok,msg):
    if not ok: raise ValueError(msg)

def digest(data):
    return sha256(data).hexdigest()

def canonical(data):
    return json.dumps(data,sort_keys=True,separators=(',',':'),allow_nan=False).encode()

def pin(data):
    return digest(canonical(data))

def valid_hash(x):
    return isinstance(x,str) and len(x)==64 and all(c in '0123456789abcdef' for c in x)

def token(x):
    return isinstance(x,str) and TOKEN.fullmatch(x) is not None

@dataclass(frozen=True)
class Scope:
    venue: str
    feed: str
    execution_profile: str
    source_id: int
    generation: int
    architecture_sha256: str
    corpus_set_sha256: str
    partition_sha256: str
    train_sha256: str
    calibration_sha256: str
    cost_sha256: str
    objective_sha256: str
    train_end: int
    calibration_end: int

    def __post_init__(self):
        require(all(token(x) for x in (self.venue,self.feed,self.execution_profile)),
                'scope identity')
        require(all(type(x) is int and 0<x<2**64 for x in
                    (self.source_id,self.generation,self.train_end,self.calibration_end))
                and self.train_end<self.calibration_end,'scope chronology')
        require(all(valid_hash(x) for x in (self.architecture_sha256,self.corpus_set_sha256,
                    self.partition_sha256,self.train_sha256,self.calibration_sha256,
                    self.cost_sha256,self.objective_sha256))
                and self.train_sha256!=self.calibration_sha256,'scope pins')

    @property
    def identity(self):
        return pin(asdict(self))

    @property
    def key(self):
        return (self.venue,self.feed,self.execution_profile)

def seed_for(scope,master_seed):
    require(type(master_seed) is int and 0<=master_seed<2**64,'master seed')
    return int(pin(dict(scope=scope.identity,master_seed=master_seed))[:16],16)

def validate_artifacts(artifacts):
    require(isinstance(artifacts,dict) and set(artifacts)==set(ROLES) and
            all(type(x) is bytes and len(x)>0 for x in artifacts.values()),'artifact roles')
    return {r:digest(artifacts[r]) for r in ROLES}

def validate_cycle(scope,cycle,result):
    require(type(result) is dict and result.get('scope_sha256')==scope.identity and
            result.get('cycle')==cycle and
            result.get('train_sha256')==scope.train_sha256 and
            result.get('calibration_sha256')==scope.calibration_sha256 and
            result.get('objective_sha256')==scope.objective_sha256 and
            result.get('cost_sha256')==scope.cost_sha256 and
            type(result.get('eligible')) is bool,'cycle binding')
    score=result.get('calibration_score')
    require(type(score) in (float,int) and math.isfinite(score),'finite calibration score')
    hashes=validate_artifacts(result.get('artifacts'))
    return score,hashes

def save_bank(root,scope,manifest,artifacts):
    # Exclusive directory creation prevents overwrite, even on interrupted runs.
    # Publish manifest last; an incomplete directory is not a loadable bank.
    target=Path(root).joinpath(*scope.key,str(scope.generation))
    target.mkdir(parents=True,exist_ok=False)
    for role in ROLES:
        with (target/(role+'.bin')).open('xb') as f:
            f.write(artifacts[role])
    with (target/'manifest.json').open('xb') as f:
        f.write(canonical(manifest))
    return target

def load_bank(root,scope):
    """Exact scope only. No fallback to another venue or previous generation."""
    target=Path(root).joinpath(*scope.key,str(scope.generation))
    manifest=json.loads((target/'manifest.json').read_bytes())
    require(manifest.get('schema')=='TBVENUEBANK01' and
            manifest.get('scope')==asdict(scope) and
            manifest.get('scope_sha256')==scope.identity and
            manifest.get('status')=='CALIBRATION_SELECTED' and
            manifest.get('production_qualified') is False,'bank scope')
    artifacts={r:(target/(r+'.bin')).read_bytes() for r in ROLES}
    require(validate_artifacts(artifacts)==manifest.get('artifacts'),'bank integrity')
    return manifest,artifacts

def _campaign(scopes,root,trainer_factory,*,cycles,master_seed,approval_pins=None):
    """Internal coordinator, for admitted scopes or isolated component tests.

    trainer_factory(scope, seed) -> fresh trainer; trainer.step(cycle) ->
    result dict bound to scope/train/calibration/objective/cost pins, finite
    calibration_score (larger is better), eligible flag and full artifact bytes.
    trainer.close() releases model, optimizer and mutable state. No model or
    optimizer from a previous scope is passed to the factory. The adapter
    must use only authorized train/calibration data; no test data is supplied.
    A scope with no eligible checkpoint stops the sequence (fail closed).
    """
    require(type(cycles) is int and 1<=cycles<=100000,'cycle budget')
    scopes=tuple(scopes)
    require(scopes and all(isinstance(s,Scope) for s in scopes),'campaign scopes')
    require(len({s.key for s in scopes})==len(scopes) and
            len({s.source_id for s in scopes})==len(scopes) and
            len({s.corpus_set_sha256 for s in scopes})==len(scopes) and
            len({s.train_sha256 for s in scopes})==len(scopes) and
            len({s.calibration_sha256 for s in scopes})==len(scopes),'duplicate scope/corpus')
    require(len({s.architecture_sha256 for s in scopes})==1,'shared architecture required')
    seeds=[seed_for(s,master_seed) for s in scopes]
    require(len(set(seeds))==len(seeds),'seed collision')
    reports=[]
    # Preflight every destination, before performing any training.
    require(all(not Path(root).joinpath(*s.key,str(s.generation)).exists() for s in scopes),
            'generation already exists')
    for s,seed in zip(scopes,seeds):
        trainer=trainer_factory(s,seed)
        best=None
        trace=[]
        try:
            for cycle in range(1,cycles+1):
                row=trainer.step(cycle)
                score,hashes=validate_cycle(s,cycle,row)
                trace.append(dict(cycle=cycle,score=score,eligible=row['eligible'],artifacts=hashes))
                if row['eligible'] and (best is None or score>best[0]):
                    best=(score,cycle,dict(row['artifacts']),hashes)
            require(best is not None,'no eligible calibration checkpoint')
            manifest=dict(schema='TBVENUEBANK01',scope=asdict(s),scope_sha256=s.identity,
                          seed=seed,selected_cycle=best[1],calibration_score=best[0],
                          artifacts=best[3],cycle_trace=trace,status='CALIBRATION_SELECTED',
                          test_qualified=False,production_qualified=False)
            if approval_pins is not None:manifest['admission_sha256']=approval_pins[s.identity]
            save_bank(root,s,manifest,best[2])
            load_bank(root,s)
            reports.append(manifest)
        finally:
            trainer.close()
        # The next factory receives a new seed and scope, never prior artifacts.
    return reports

def campaign(scopes,root,trainer_factory,*,cycles,master_seed,admissions=None):
    """Public campaign: independently pinned approvals are mandatory.

    admissions maps Scope.identity to (approval JSON path, separately trusted
    SHA256). Every scope is verified before any factory invocation. The adapter
    receives only its own train/calibration Dataset tuples, never test paths.
    Python callbacks are trusted code, not a filesystem sandbox.
    """
    from venue_admission import verify
    scopes=tuple(scopes)
    require(scopes and all(isinstance(s,Scope) for s in scopes) and
            isinstance(admissions,dict) and set(admissions)=={s.identity for s in scopes},
            'all scopes require independently reviewed corpus approvals')
    approved={}
    upstream=set();entities=set();streams=set()
    for s in scopes:
        path,expected=admissions[s.identity]
        a=verify(s,path,expected)
        require(a.upstream_id not in upstream and a.entity_id not in entities and
                not streams.intersection(a.streams),'non-independent market-maker corpus')
        upstream.add(a.upstream_id);entities.add(a.entity_id);streams.update(a.streams)
        approved[s.identity]=a
    def checked_factory(s,seed):
        a=verify(s,*admissions[s.identity])
        require(a==approved[s.identity],'admission changed before training')
        return trainer_factory(s,seed,a.train,a.calibration)
    return _campaign(scopes,root,checked_factory,cycles=cycles,master_seed=master_seed,
                     approval_pins={k:a.approval_sha256 for k,a in approved.items()})


def bind_replay(manifest,scope,corpus_manifest,config):
    """Offline identity guard for an eventual native loader/export adapter."""
    require(manifest.get('schema')=='TBVENUEBANK01' and
            manifest.get('scope')==asdict(scope) and
            manifest.get('scope_sha256')==scope.identity and
            manifest.get('status')=='CALIBRATION_SELECTED' and
            corpus_manifest.get('source_id')==scope.source_id and
            corpus_manifest.get('partition_sha256')==scope.partition_sha256 and
            config.get('venue')==scope.venue and config.get('feed')==scope.feed and
            config.get('execution_profile')==scope.execution_profile and
            config.get('cost_sha256')==scope.cost_sha256 and
            config.get('model_bank_sha256')==pin(manifest),'replay scope mismatch')
    return True
