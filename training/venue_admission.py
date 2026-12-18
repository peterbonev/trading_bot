"""Offline market-maker admission. Operator-reviewed evidence is the trust root.

Hash pins establish integrity, not origin authenticity. This gate consumes
only local files; no network, trainer, model or production order authority.
"""
from dataclasses import dataclass, asdict
import hashlib
import json
from pathlib import Path
import math
from calendar_corpus import decode, WIRE_BYTES
from venue_training import Scope, pin, token, valid_hash

SPLITS=('train','calibration','test')
BASES=('bid','ask','midpoint')


def need(ok,msg):
    if not ok:raise ValueError(msg)


def file_digest(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def read(root,ref,*,json_file=False):
    need(type(ref) is dict and set(ref)=={'path','sha256'} and type(ref['path']) is str and
         valid_hash(ref['sha256']),'artifact reference')
    rel=Path(ref['path'])
    need(not rel.is_absolute() and rel.parts and '..' not in rel.parts,'bundle relative path')
    path=root.joinpath(rel)
    need(path.resolve().is_relative_to(root) and path.is_file() and not path.is_symlink(),'artifact path')
    if json_file:
        raw=path.read_bytes()
        need(hashlib.sha256(raw).hexdigest()==ref['sha256'],'artifact digest: '+str(rel))
        return json.loads(raw)
    need(file_digest(path)==ref['sha256'],'artifact digest: '+str(rel))
    return path


def evidence(root,refs):
    need(type(refs) is list and refs and len(refs)<=10000,'review evidence missing')
    for ref in refs:
        path=read(root,ref);need(path.stat().st_size>0,'empty review evidence')


@dataclass(frozen=True)
class Dataset:
    symbol: str
    features: Path
    labels: Path
    features_sha256: str
    labels_sha256: str


@dataclass(frozen=True)
class Admission:
    approval_sha256: str
    upstream_id: str
    entity_id: str
    streams: tuple
    train: tuple
    calibration: tuple


def verify_split(root,split,feature_ref,label_ref,receipt_refs,scope,ratio,review):
    name=split['name'];lo,hi=split['start'],split['end']
    need(type(lo) is int and type(hi) is int and lo<hi and name in SPLITS,'split bounds')
    feature=read(root,feature_ref);label=read(root,label_ref)
    evidence(root,receipt_refs)
    receipt_pins={x['sha256'] for x in receipt_refs}
    need(feature_ref['sha256']==split['features_sha256'],'feature pin')
    labels=json.loads(label.read_bytes())
    need(file_digest(label)==label_ref['sha256'],'labels changed')
    need(labels['schema']=='TBLABELS01' and labels['split']==name and labels['provider']==ratio['provider']
         and labels['symbol']==ratio['symbol'] and labels['stream_sha256']==ratio['stream_sha256']
         and labels['features_sha256']==feature_ref['sha256'] and labels['cost_sha256']==scope.cost_sha256
         and labels['objective_sha256']==scope.objective_sha256 and labels['generator_sha256']==review['label_generator_sha256'],
         'label scope')
    rows=split['rows'];targets=labels['rows']
    need(type(rows) is list and type(targets) is list and len(rows)==len(targets)>0
         and feature.stat().st_size==len(rows)*WIRE_BYTES,'feature/label count')
    previous=lo
    with feature.open('rb') as f:
        for x,y in zip(rows,targets):
            raw=f.read(WIRE_BYTES);packet=decode(raw)
            d,a,b=x['decision'],x['feature_start'],x['label_end']
            need(all(type(v) is int for v in (a,b,d)) and lo<=a<d<b<=hi and previous<d and
                 d%ratio['cadence']==0 and b-d==ratio['horizon'] and
                 packet.origin==d and packet.calendar[1]==a and
                 hashlib.sha256(raw).hexdigest()==x['packet_sha256'],'actual feature dependencies')
            need(type(y) is dict and set(y)=={'decision','packet_sha256','label_end','target','replay_receipt_sha256'}
                 and y['decision']==d and y['packet_sha256']==x['packet_sha256']
                 and type(y['label_end']) is int and d<y['label_end']<=b
                 and y['replay_receipt_sha256'] in receipt_pins and y['target'] is not None,'label dependency')
            # Reject non-finite targets; semantic/native replay validation is
            # explicitly attested by the local independent reviewer.
            json.dumps(y['target'],allow_nan=False)
            previous=d
        need(not f.read(1),'feature trailing bytes')
    need(file_digest(feature)==feature_ref['sha256'] and file_digest(label)==label_ref['sha256'],'dataset changed')
    return Dataset(ratio['symbol'],feature,label,feature_ref['sha256'],label_ref['sha256'])


def inspect(root,scope,approval):
    need(isinstance(scope,Scope) and approval['schema']=='TBVENUEADMISSION01' and approval['scope']==asdict(scope),'approval scope')
    review=approval['identity']
    need(review['venue']==scope.venue and review['feed']==scope.feed and review['execution_profile']==scope.execution_profile
         and review['source_id']==scope.source_id and token(review['upstream_id']) and token(review['entity_id'])
         and isinstance(review['legal_entity'],str) and review['legal_entity'].strip()
         and review['quote_semantics']=='executable_bid_ask' and review['source_kind']=='real_archive'
         and all(review[k] is True for k in ('identity_reviewed','terms_reviewed','archive_origin_reviewed',
                                           'independent_quote_origin_reviewed','native_build_reviewed','labels_replay_reviewed'))
         and isinstance(review['reviewer'],str) and review['reviewer'].strip()
         and valid_hash(review['label_generator_sha256']),'independent venue review')
    evidence(root,review['evidence'])
    for k in ('architecture','cost','objective','label_generator'):
        ref=approval[k];read(root,ref)
        expected=review['label_generator_sha256'] if k=='label_generator' else getattr(scope,k+'_sha256')
        need(ref['sha256']==expected,'scope artifact: '+k)
    binaries=approval['native_binaries']
    need(set(binaries)=={'m1','h1','ratio'},'native build roster')
    for ref in binaries.values():read(root,ref)
    rows=approval['corpora']
    need(type(rows) is list and 0<len(rows)<=64,'corpus set')
    datasets={k:[] for k in SPLITS};corpora=[];partitions=[];streams=set();symbols=set()
    for row in rows:
        refs=row['artifacts'];need(set(refs)=={'report','calendar','stream','m1','h1','ratio'},'corpus artifacts')
        r,cal,m,h,q=[read(root,refs[k],json_file=True) for k in ('report','calendar','m1','h1','ratio')]
        stream=read(root,refs['stream']);c=r['corpus'];s=c['stream'];symbol=c['symbol'];provider=c['provider']
        need(symbol in ('EURUSD','GBPUSD','XAUUSD','XAGUSD') and symbol not in symbols and
             provider in ('dukascopy','fxcm','histdata') and c['lineage']==row['archive_lineage']
             and row['upstream_id']==review['upstream_id'] and s['stream_sha256']==refs['stream']['sha256']
             and s['stream_sha256'] not in streams and stream.stat().st_size==8+32*s['count'],'corpus identity')
        evidence(root,row['contract_and_origin_evidence'])
        need(r['schema']=='TBPROVIDEROFFLINE01' and r['status']=='DIAGNOSTIC_STREAM_PASS_PROVENANCE_HOLD'
             and r['training_qualified'] is False and not r['blockers'] and c['schema']=='TBPROVIDERCORPUS01'
             and c['status']=='STRUCTURAL_PASS' and not c['blockers'] and c['coverage']['structural_ready'] is True
             and c['end']-c['start']>=120*1440 and pin(cal)==c['calendar_sha256'],'diagnostic coverage')
        for x,key,schema,status in ((m,'m1','TBREALM1PARITY01','M1_BINARY_PARITY_PASS'),(h,'h1','TBH1NATIVEPARITY01','H1_BINARY_PARITY_PASS'),
                                (q,'ratio','TBRATIOOFFLINE01','RATIO_FORMULA_AND_ROUTE_PASS')):
            need(x['schema']==schema and x['status']==status and x['training_qualified'] is False
                 and (x['provider'],x['symbol'],x['stream_sha256'],x['calendar_sha256'],x['report_sha256'])==
                 (provider,symbol,s['stream_sha256'],c['calendar_sha256'],refs['report']['sha256'])
                 and x['executable_sha256']==binaries[key]['sha256'],'parity artifact scope')
        need([x['basis'] for x in m['rows']]==list(BASES) and
             all(x['quotes']==s['count'] and x['bars']==c['coverage']['observed_open_minutes'] and valid_hash(x['bars_sha256']) for x in m['rows'])
             and h['start']==c['start'] and h['end']==c['end'] and h['max_gap_ms']==c['max_gap_ms']
             and h['quotes']==s['count'] and h['paired_h1']==h['expected_h1']==r['h1']['paired_h1']>=101
             and h['missing_h1']==r['h1']['missing_h1']==0 and q['feature_dependencies_verified'] is True
             and q['start']==c['start'] and q['end']==c['end'] and q['price_basis']==c['price_basis']
             and [x['basis'] for x in q['whole']]==list(BASES)
             and all(x['ready']>0 and x['quotes']==s['count'] and x['bars']==c['coverage']['observed_open_minutes'] for x in q['whole']),
             'parity coverage')
        need([x['name'] for x in q['splits']]==list(SPLITS) and type(q['embargo']) is int and q['embargo']>=0
             and type(q['horizon']) is int and 1<=q['horizon']<=240 and q['cadence'] in (60,240)
             and 50<=q['minimum']<=200,'split policy')
        expected=((c['start'],scope.train_end),(scope.train_end+q['embargo'],scope.calibration_end),
                  (scope.calibration_end+q['embargo'],c['end']))
        need([(x['start'],x['end']) for x in q['splits']]==list(expected),'scope split boundaries')
        need(set(row['features'])==set(row['labels'])==set(row['replay_receipts'])==set(SPLITS),'split artifact roster')
        for x in q['splits']:
            name=x['name'];datasets[name].append(verify_split(root,x,row['features'][name],row['labels'][name],row['replay_receipts'][name],scope,q,review))
        corpora.append(dict(symbol=symbol,provider=provider,stream_sha256=s['stream_sha256'],report_sha256=refs['report']['sha256'],
                            calendar_sha256=c['calendar_sha256'],ratio_sha256=refs['ratio']['sha256'],
                            identity_evidence_sha256=pin(row['contract_and_origin_evidence'])))
        partitions.append(dict(symbol=symbol,windows=expected,embargo=q['embargo'],horizon=q['horizon'],cadence=q['cadence'],minimum=q['minimum']))
        streams.add(s['stream_sha256']);symbols.add(symbol)
    def ordered(seq):return sorted(seq,key=lambda x:x['symbol'])
    def set_pin(name):
        return pin(ordered([dict(symbol=x.symbol,features_sha256=x.features_sha256,labels_sha256=x.labels_sha256) for x in datasets[name]]))
    derived=dict(corpus_set_sha256=pin(ordered(corpora)),partition_sha256=pin(ordered(partitions)),
                 train_sha256=set_pin('train'),calibration_sha256=set_pin('calibration'))
    need(len({set_pin(k) for k in SPLITS})==3,'duplicate split dataset')
    return derived,streams,datasets,review


def verify(scope,path,trusted_sha256):
    path=Path(path).resolve();raw=path.read_bytes()
    need(valid_hash(trusted_sha256) and hashlib.sha256(raw).hexdigest()==trusted_sha256,'externally approved manifest digest required')
    approval=json.loads(raw)
    derived,streams,data,review=inspect(path.parent,scope,approval)
    need(all(getattr(scope,k)==v for k,v in derived.items()),'derived scope digests: '+json.dumps(derived,sort_keys=True))
    need(path.read_bytes()==raw,'approval changed')
    return Admission(trusted_sha256,review['upstream_id'],review['entity_id'],tuple(sorted(streams)),
                     tuple(sorted(data['train'],key=lambda x:x.symbol)),tuple(sorted(data['calibration'],key=lambda x:x.symbol)))


def main():
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--approval',required=True,type=Path)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument('--derive',action='store_true')
    g.add_argument('--trusted-sha256')
    a=p.parse_args()
    path=a.approval.resolve()
    approval=json.loads(path.read_bytes())
    scope=Scope(**approval['scope'])
    if a.derive:
        derived,_,_,_=inspect(path.parent,scope,approval)
        print(json.dumps(dict(status='DERIVED_PINS_NOT_APPROVAL',scope_pins=derived,training_started=False),sort_keys=True))
    else:
        admission=verify(scope,path,a.trusted_sha256)
        print(json.dumps(dict(status='REVIEWED_ADMISSION_VERIFIED',approval_sha256=admission.approval_sha256,
                              training_started=False,production_qualified=False),sort_keys=True))
    return 0


if __name__=='__main__':raise SystemExit(main())
