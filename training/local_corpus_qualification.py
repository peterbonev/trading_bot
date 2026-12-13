"""One-command local technical qualification. No acquisition and no training."""
import argparse
import json
from pathlib import Path
from provider_real_parity import run as m1
from provider_h1_parity import run as h1
from provider_ratio_qualification import run as ratios


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('report','calendar','stream','build-dir','output'):p.add_argument('--'+k,type=Path,required=True)
    for k in ('train-end','calibration-end','embargo','horizon'):p.add_argument('--'+k,type=int,required=True)
    p.add_argument('--minimum',type=int,default=50)
    p.add_argument('--cadence',type=int,choices=(60,240),default=60)
    a=p.parse_args()
    binaries=[a.build_dir/x for x in ('test_real_quote_parity_dump','test_real_h1_parity_dump','test_dynamic_ratio_dump')]
    if not all(x.is_file() for x in binaries):raise ValueError('build all offline qualification targets first')
    a.output.mkdir(exist_ok=False)
    m1(a.report,a.calendar,a.stream,binaries[0],a.output/'m1.json')
    h1(a.report,a.calendar,a.stream,binaries[1],a.output/'h1.json')
    ratios(a.report,a.calendar,a.stream,binaries[2],a.output/'ratios',a.train_end,a.calibration_end,
           a.embargo,a.horizon,a.minimum,a.cadence)
    result=dict(schema='TBOFFLINEQUALIFICATION01',status='TECHNICAL_PARITY_PASS_REVIEW_HOLD',
                source_authenticated=False,labels_verified=False,training_qualified=False)
    with (a.output/'result.json').open('x') as f:json.dump(result,f,sort_keys=True)
    print(json.dumps(result));return 2


if __name__=='__main__':raise SystemExit(main())
