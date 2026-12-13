"""Rebuild local Binance evidence and invoke existing native parity drivers.

A successful campaign is still diagnostic; never modifies venue admission.
"""
import argparse
import json
from pathlib import Path
import tempfile
from binance_native_corpus import build, checked, file_pin, canonical, pin
from external_research_feeds import need


def verify_bundle(plan,bundle):
    plan=Path(plan).resolve();bundle=Path(bundle).resolve()
    with tempfile.TemporaryDirectory() as tmp:
        rebuilt=Path(tmp)/'rebuilt';r=build(plan,rebuilt)
        need(r['status']=='DIAGNOSTIC_STREAM_PASS_PROVENANCE_HOLD' and not r['blockers'],'structural corpus hold')
        names=('report.json','quotes.tbq','quotes.evidence.jsonl')
        for name in names:
            p=bundle/name
            need(p.is_file() and not p.is_symlink() and file_pin(p)==file_pin(rebuilt/name),'bundle reconstruction mismatch: '+name)
    return r


def run(plan,bundle,config,output):
    from provider_real_parity import run as m1
    from provider_h1_parity import run as h1
    from provider_ratio_qualification import run as ratios
    plan=Path(plan).resolve();bundle=Path(bundle).resolve();config=Path(config).resolve();output=Path(output)
    cfgraw=config.read_bytes();c=json.loads(cfgraw)
    need(c['schema']=='TBBINANCEPARITYPLAN01' and set(c['binaries'])=={'m1','h1','ratio'},'parity plan')
    exes={k:checked(config.parent,v) for k,v in c['binaries'].items()}
    r=verify_bundle(plan,bundle);p=json.loads(plan.read_bytes());cal=checked(plan.parent,p['calendar'])
    report=bundle/'report.json';stream=bundle/'quotes.tbq';side=bundle/'quotes.evidence.jsonl'
    original={x:file_pin(x) for x in (plan,cal,report,stream,side)}
    output.mkdir(exist_ok=False)
    a=m1(report,cal,stream,exes['m1'],output/'m1.json')
    b=h1(report,cal,stream,exes['h1'],output/'h1.json')
    d=ratios(report,cal,stream,exes['ratio'],output/'ratio',c['train_end'],c['calibration_end'],c['embargo'],c['horizon'],c['minimum'],c['cadence'])
    need([a['status'],b['status'],d['status']]==['M1_BINARY_PARITY_PASS','H1_BINARY_PARITY_PASS','RATIO_FORMULA_AND_ROUTE_PASS'],'native parity hold')
    for key,x in zip(('m1','h1','ratio'),(a,b,d)):
        need(x['provider']=='binance' and x['symbol']==r['corpus']['symbol'] and
             x['stream_sha256']==original[stream] and x['report_sha256']==original[report] and
             x['calendar_sha256']==r['corpus']['calendar_sha256'] and x['executable_sha256']==c['binaries'][key]['sha256'] and
             x['training_qualified'] is False,'parity identity')
    need(all(file_pin(x)==v for x,v in original.items()) and config.read_bytes()==cfgraw and
         all(file_pin(exes[k])==c['binaries'][k]['sha256'] for k in exes),'parity inputs changed')
    result=dict(schema='TBBINANCEPARITY01',symbol=r['corpus']['symbol'],stream_sha256=original[stream],
                quote_evidence_sha256=original[side],report_sha256=original[report],config_sha256=file_pin(config),
                parity_sha256={k:file_pin(output/name) for k,name in (('m1','m1.json'),('h1','h1.json'),('ratio','ratio/result.json'))},
                status='NATIVE_PARITY_PASS_ADMISSION_HOLD',source_authenticated=False,training_qualified=False,
                economic_qualified=False,production_qualified=False)
    with (output/'result.json').open('xb') as f:f.write(canonical(result)+b'\n')
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('plan','bundle','config','output'):p.add_argument('--'+k,required=True,type=Path)
    a=p.parse_args();run(a.plan,a.bundle,a.config,a.output);return 0


if __name__=='__main__':raise SystemExit(main())
