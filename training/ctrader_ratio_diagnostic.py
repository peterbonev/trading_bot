"""Three-basis cTrader ratio diagnostic; does not create admission evidence."""
import argparse
import json
from pathlib import Path
import tempfile


def run(bundle, calendar, m1, h1, ratio, trusted):
    from ctrader_diagnostic_parity import run as bar_parity, digest, need, pin
    from provider_ratio_qualification import replay, BASES
    bundle, calendar, m1, h1, ratio = map(Path, (bundle, calendar, m1, h1, ratio))
    paths = dict(report=bundle/'report.json', stream=bundle/'quotes.tbq',
                 sidecar=bundle/'quotes.evidence.jsonl', calendar=calendar,
                 m1=m1, h1=h1, ratio=ratio)
    need(type(trusted) is dict and {k:digest(v) for k,v in paths.items()}==trusted,
         'independent artifact pins')
    bars = bar_parity(bundle, calendar, m1, h1,
                      {k:v for k,v in trusted.items() if k!='ratio'})
    need(bars['status']=='NATIVE_BAR_PARITY_PASS_ADMISSION_HOLD' and
         bars['schema']=='TBCTRADERDIAGNOSTICPARITY01', 'bar diagnostic')
    report=json.loads(paths['report'].read_bytes());cal=json.loads(calendar.read_bytes())
    start,end=report['start_ms']//60000,report['end_ms']//60000
    identity=cal['identity']
    need(set(cal)=={'identity','start','end','sessions'} and type(identity) is int
         and 0<identity<2**64 and pin(cal)==report['calendar_sha256'], 'calendar identity')
    sessions=[(max(a,start),min(b,end)) for a,b in cal['sessions'] if max(a,start)<min(b,end)]
    count=sum(b-a for a,b in sessions);summaries=[]
    with tempfile.TemporaryDirectory() as d:
        for i,basis in enumerate(BASES):
            work=Path(d)/basis;work.mkdir()
            x=replay(paths['stream'],ratio,work,sessions,identity,start,end,i,50,60,60)
            need(x['source_quotes']==x['quotes']==bars['quotes'] and x['bars']==count
                 and x['ready']>0 and x['probes']>=x['ready'] and not x['rows'], 'ratio coverage')
            summaries.append(dict(basis=basis,**x))
    need({k:digest(v) for k,v in paths.items()}==trusted,'inputs changed')
    return dict(schema='TBCTRADERDIAGNOSTICRATIO01',status='RATIO_FORMULA_AND_ROUTE_PASS_ADMISSION_HOLD',
                pins=trusted,bar_parity=bars,ratios=summaries,minimum=50,cadence=60,
                mathematical_ratio_parity_verified=True,source_authenticated=False,
                execution_qualified=False,training_qualified=False,production_qualified=False)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('bundle','calendar','m1','h1','ratio','pins'):
        p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args();trusted=json.loads(a.pins.read_bytes())
    print(json.dumps(run(a.bundle,a.calendar,a.m1,a.h1,a.ratio,trusted),sort_keys=True))

if __name__=='__main__':main()
