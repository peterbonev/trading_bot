"""Independent provider readiness orchestration; never launches training."""
import argparse
import json
import lzma
import struct
import zipfile
import zlib
from pathlib import Path
from provider_archive_inventory import SCOPES, expected, scan, load, need
from archive_receipt_review import canonical, sha

FIELDS={'provider','symbol','profile','profile_sha256','profile_evidence','calendar',
        'calendar_sha256','calendar_evidence','calendar_evidence_sha256','start','end',
        'max_gap_ms','basis'}
PATHS=('profile','profile_evidence','calendar','calendar_evidence')


def write(path,value):
    with path.open('xb') as f:f.write(canonical(value)+b'\n')


def run(config_path,root,out,*,planner,registry,builder):
    config_path=Path(config_path);out=Path(out)
    config=json.loads(load(config_path));need(type(config) is dict and set(config)=={'cases'} and
         type(config['cases']) is list,'campaign schema')
    cases={}
    for c in config['cases']:
        need(type(c) is dict and set(c)==FIELDS,'case schema')
        key=(c['provider'],c['symbol'])
        need(key in SCOPES and key not in cases,'scope duplicate or unsupported');cases[key]=c
    out.mkdir(exist_ok=False)
    rows=[]
    for provider,symbol in SCOPES:
        key=provider,symbol;row=dict(provider=provider,symbol=symbol,training_qualified=False)
        if key not in cases:
            row['status']='NOT_CONFIGURED';rows.append(row);continue
        try:
            c=dict(cases[key])
            for k in PATHS:
                need(type(c[k]) is str and c[k].strip(),'input path')
                c[k]=str((config_path.parent/c[k]).resolve())
            profile=json.loads(load(c['profile']));cal=json.loads(load(c['calendar']))
            need(sha(canonical(profile))==c['profile_sha256'] and
                 sha(canonical(cal))==c['calendar_sha256'] and
                 sha(load(c['profile_evidence']))==profile['evidence_sha256'] and
                 sha(load(c['calendar_evidence']))==c['calendar_evidence_sha256'],'evidence pins')
            units=expected(provider,symbol,cal,c['start'],c['end'],planner)
            inv=scan(root,provider,symbol,units,registry[provider]['lineage'],planner,profile)
            name=provider+'-'+symbol
            write(out/(name+'-inventory.json'),inv)
            row.update(expected=inv['expected'],counts=inv['counts'],inventory_sha256=sha(canonical(inv)))
            if inv['status']!='REQUEST_INVENTORY_PASS':row['status']='INVENTORY_HOLD'
            else:
                plan=out/(name+'-plan.json');write(plan,dict(c,archives=inv['archives']))
                result=builder(plan,out/name)
                need(result['schema']=='TBPROVIDEROFFLINE01' and result['corpus']['provider']==provider and
                     result['corpus']['symbol']==symbol and result['training_qualified'] is False and
                     result['execution_qualified'] is False,'builder scope/gates')
                h=result['h1'];row['paired_h1']=None if h is None else h['paired_h1']
                row['corpus_report_sha256']=sha(canonical(result))
                if result['status']=='DIAGNOSTIC_STREAM_PASS_PROVENANCE_HOLD':
                    need(not result['blockers'] and h is not None and type(h['paired_h1']) is int and
                         h['paired_h1']>=101 and h['missing_h1']==0 and c['end']-c['start']>=120*1440,
                         'diagnostic coverage gate')
                    row['status']='DIAGNOSTIC_PASS_PROVENANCE_HOLD'
                else:row['status']='CORPUS_HOLD'
        except (OSError,ValueError,TypeError,KeyError,AttributeError,OverflowError,EOFError,
                lzma.LZMAError,struct.error,zipfile.BadZipFile,zlib.error) as e:
            row.update(status='ERROR_HOLD',error=f'{type(e).__name__}: {str(e)[:300]}')
        rows.append(row)
    report=dict(schema='TBPROVIDERREADINESS01',config_sha256=sha(canonical(config)),scopes=len(rows),
                configured=len(cases),diagnostic_pass=sum(r['status']=='DIAGNOSTIC_PASS_PROVENANCE_HOLD' for r in rows),
                rows=rows,status='TRAINING_HOLD',source_authenticated=False,training_qualified=False,
                economic_qualified=False,production_qualified=False)
    write(out/'readiness.json',report)
    return report


def main():
    from anonymous_acquisition import plan, REGISTRY
    from provider_corpus_offline import run as build
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('config','root','output'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--terms-reviewed',action='store_true');a=p.parse_args()
    need(a.terms_reviewed,'review provider terms and source evidence first')
    report=run(a.config,a.root,a.output,planner=plan,registry=REGISTRY,builder=build)
    print(json.dumps(report,indent=2));return 2  # no training authority in this stage


if __name__=='__main__':raise SystemExit(main())
