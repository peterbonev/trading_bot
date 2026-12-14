"""Offline funding objective binding; deliberately not a TBLABELS01 exporter."""
import json
from binance_funding_v2 import ARMS, METALS, need, pin, sha, uint, reconcile

OBJECTIVE = dict(schema='TBFUNDINGOBJECTIVE01', arms=list(ARMS),
                 target='funding_adjusted_native_net_bps_by_arm',
                 currency='USDT', settlement='linear', training_qualified=False)


def evaluate(parent, sidecar, segment, receipt, report_raw, candidate, policy,
             funding, library, trusted, manifest_raw, config_raw, objective_raw,
             review_pins, *, parent_index=None, max_segment_rows=1000000):
    m,c,o=map(json.loads,(manifest_raw,config_raw,objective_raw))
    pins=dict(manifest=sha(manifest_raw),config=sha(config_raw),objective=sha(objective_raw))
    need(pins==review_pins and o==OBJECTIVE,'review or objective mismatch')
    report=json.loads(report_raw)['corpus']
    need(m['schema']=='TBMULTICORPUS01' and m['status']=='STRUCTURAL_PASS' and
         m['provider']=='binance' and m['lineage']=='binance_um_tradfi' and m['symbol'] in METALS and
         all(m[k]==report[k] for k in ('provider','lineage','symbol')) and
         m['count']==report['stream']['count'] and m['stream_sha256']==(sha(parent) if parent_index is None else parent_index.parent_sha) and
         all(uint(m[k]) and m[k]==candidate[k] for k in ('source_id','instrument_id')) and
         candidate['manifest_sha256']==pin(m) and candidate['replay_config_sha256']==pins['config'],
         'manifest or configuration binding')
    need(c['schema']=='TBFUNDINGREPLAYCONFIG01' and c['objective_sha256']==pins['objective'] and
         c['cost_policy_sha256']==pin(policy)==candidate['cost_policy_sha256'] and
         c['legacy_cost_decomposition']=='commission_only_plus_separate_amendment' and
         c['settlement']=='linear_usdt' and
         all(c[k]==policy[k] for k in ('legacy_round_trip_bps','amendment_bps','entry_fee','exit_fee')),
         'cost decomposition or objective binding')
    result=reconcile(parent,sidecar,segment,receipt,report_raw,candidate,policy,funding,library,trusted,
                     parent_index=parent_index,max_segment_rows=max_segment_rows)
    rows=result['result'];need([a['arm'] for a in rows]==list(ARMS),'arm order')
    return dict(schema='TBFUNDINGOBJECTIVE_REVIEW01',review_pins=pins,
                receipt_pins=result['pins'],manifest_sha256=pin(m),
                values={a['arm']:a['net_bps'] for a in rows},
                delta_bps={a['arm']:a['net_bps']-rows[0]['net_bps'] for a in rows},
                status='DIAGNOSTIC_OBJECTIVE_HOLD',source_authenticated=False,
                training_qualified=False,economic_qualified=False,production_qualified=False)
