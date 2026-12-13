"""Offline adapter for completed native four-arm economic replay labels.

This does not run replay or invent missing/no-trade targets. The native
exporter must bind each candidate to its exact fold-local feature packet.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
from venue_training import pin, valid_hash

ARMS=('fixed','pc_only','mbv_only','combined')


def need(ok,msg):
    if not ok:raise ValueError(msg)


def raw(path):return Path(path).read_bytes()
def sha(data):return hashlib.sha256(data).hexdigest()


def build(ratio_path,split,manifest_path,roster_path,results_path,config_path,cost_path,objective_path,output):
    r=json.loads(raw(ratio_path));m=json.loads(raw(manifest_path));roster=json.loads(raw(roster_path))
    result_raw=raw(results_path);results=json.loads(result_raw);config_raw=raw(config_path)
    config=json.loads(config_raw);cost_pin=sha(raw(cost_path));objective_raw=raw(objective_path)
    objective=json.loads(objective_raw);objective_pin=sha(objective_raw)
    need(objective=={'schema':'TBFOURARMOBJECTIVE01','arms':list(ARMS),'target':'native_net_bps_by_arm'},
         'explicit four-arm objective required')
    need(config['cost_sha256']==cost_pin and config['objective_sha256']==objective_pin,'reviewed native configuration pins')
    need(r['schema']=='TBRATIOOFFLINE01' and r['status']=='RATIO_FORMULA_AND_ROUTE_PASS' and
         m['schema']=='TBMULTICORPUS01' and m['status']=='STRUCTURAL_PASS' and
         all(m[k]==r[k] for k in ('provider','symbol','stream_sha256','calendar_sha256','start','end')),
         'corpus scope')
    s,=[x for x in r['splits'] if x['name']==split]
    rows={x['decision']:x for x in s['rows']}
    need(rows and len(rows)==len(s['rows']) and type(roster) is list and type(results) is list,'candidate roster')
    candidates={}
    for c in roster:
        d=c['origin'];x=rows.get(d)
        need(x is not None and d not in candidates and c['manifest_sha256']==pin(m) and
             c['packet_sha256']==x['packet_sha256'] and c['dependency']==x['feature_start'] and
             type(c['entry_sequence']) is int and 0<c['entry_sequence']<=m['count'] and
             type(c['entry_ms']) is int and type(c['deadline_ms']) is int and
             d==c['entry_ms']//60000 and c['entry_ms']<c['deadline_ms']<x['label_end']*60000 and
             c['deadline']==(c['deadline_ms']+59999)//60000 and c['deadline']<=x['label_end'] and
             c['replay_config_sha256']==sha(config_raw) and valid_hash(c['segment_sha256']),'native candidate scope')
        candidates[d]=c
    need(set(candidates)==set(rows),'missing candidate; no imputed label')
    by={pin(c):c for c in candidates.values()};seen=set();targets=[]
    for z in results:
        k=z['candidate_sha256'];c=by.get(k)
        need(c is not None and k not in seen and z['manifest_sha256']==pin(m) and
             z['entry_sequence']==c['entry_sequence'] and z['replay_config_sha256']==c['replay_config_sha256'] and
             z['segment_sha256']==c['segment_sha256'] and z['complete'] is True and
             z['evidence_complete'] is True and type(z['result']) is list and len(z['result'])==4,'native result binding')
        seen.add(k)
        d=c['origin'];x=rows[d]
        for y in z['result']:
            need(y['status']==1 and type(y['net_bps']) in (int,float) and math.isfinite(y['net_bps']) and
                 type(y['close_ms']) is int and c['entry_ms']<=y['close_ms']<=c['deadline_ms'],'incomplete settlement')
        label_end=max(y['close_ms'] for y in z['result'])//60000+1
        need(d<label_end<=x['label_end'],'label boundary')
        targets.append(dict(decision=d,packet_sha256=x['packet_sha256'],label_end=label_end,
                            target={arm:y['net_bps'] for arm,y in zip(ARMS,z['result'])},
                            replay_receipt_sha256=sha(result_raw)))
    need(seen==set(by),'missing native results')
    data=dict(schema='TBLABELS01',provider=r['provider'],symbol=r['symbol'],split=split,
              stream_sha256=r['stream_sha256'],features_sha256=s['features_sha256'],
              cost_sha256=cost_pin,objective_sha256=objective_pin,generator_sha256=sha(raw(__file__)),
              rows=sorted(targets,key=lambda x:x['decision']))
    with Path(output).open('x') as f:json.dump(data,f,sort_keys=True,separators=(',',':'),allow_nan=False)
    return data


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('ratio','manifest','roster','results','config','cost','objective','output'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--split',choices=('train','calibration','test'),required=True)
    a=p.parse_args()
    build(a.ratio,a.split,a.manifest,a.roster,a.results,a.config,a.cost,a.objective,a.output)
    return 2


if __name__=='__main__':raise SystemExit(main())
