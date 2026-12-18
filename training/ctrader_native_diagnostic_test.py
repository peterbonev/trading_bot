"""Synthetic reconstructed-state -> actual native M1/H1 and formula parity."""
import json,sys,tempfile
from pathlib import Path
from ctrader_diagnostic_parity import run,digest,pin
from dynamic_ratio_component_test import fixture,compare,start


def main(m1,h1,ratio):
    m1,h1,ratio=map(lambda p:Path(p).resolve(),(m1,h1,ratio))
    sessions=[(start,start+6000),(start+6240,start+15000)]
    with tempfile.TemporaryDirectory() as d:
        d=Path(d);cal=d/'calendar.json';stream=d/'quotes.tbq';side=d/'quotes.evidence.jsonl';report=d/'report.json'
        calendar=dict(identity=11,start=start,end=start+15000,sessions=sessions);cal.write_text(json.dumps(calendar))
        _,raw,n=fixture(sessions,0);stream.write_bytes(raw)
        side.write_text('SYNTHETIC STATE FIXTURE ONLY; not independently reconstructed capture evidence\n')
        payload=dict(schema='TBCTRADERSTATESTREAM01',status='RECONSTRUCTED_STREAM_DIAGNOSTIC_ONLY',
                     stream_sha256=digest(stream),sidecar_sha256=digest(side),calendar_sha256=pin(calendar),
                     start_ms=start*60000,end_ms=(start+15000)*60000,gap_ms=30000,
                     diagnostic=dict(paired_h1=246,quotes=n),source_authenticated=False,
                     execution_qualified=False,training_qualified=False,production_qualified=False)
        report.write_text(json.dumps(payload));paths=dict(report=report,stream=stream,sidecar=side,calendar=cal,m1=m1,h1=h1)
        pins={k:digest(v) for k,v in paths.items()};ratio_pin=digest(ratio)
        result=run(d,cal,m1,h1,pins);assert result['paired_h1']==246 and result['quotes']==29520
        assert all(x['bars']==14760 for x in result['m1'])
        for basis in range(3):
            bars,same,count=fixture(sessions,basis);assert same==raw and count==n
            probes,ready,worst=compare(sessions,bars,raw,60,basis,ratio)
            assert probes==246 and ready==47
            print('cTrader synthetic diagnostic basis',basis,probes,ready,worst,flush=True)
        assert pins=={k:digest(v) for k,v in paths.items()} and ratio_pin==digest(ratio)
        assert not result['source_authenticated'] and not result['training_qualified']
        print('Native diagnostic PASS:',n,'quote states,',result['paired_h1'],'paired H1, three bases; synthetic only')

if __name__=='__main__':main(*sys.argv[1:])
