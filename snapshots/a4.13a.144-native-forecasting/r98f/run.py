"""R98F: frozen native inputs to three independent offline account arms."""
import argparse
import json
import shutil
import sys
import tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'r95'), str(ROOT/'r96')]
from r98f.frozen import freeze_side, frozen_rows, candle_digest, pin, sha, check, warning_factory


def run(root, candle_path, calendar_path, calendar_sha, review_path, review_sha, oracle, spec, native_pin, latency_ms, cost=5.):
    from candles import open_stream, check_pairs, candles, events, FRAMES
    from coverage_gate import audit
    from r97d.execution import contexts, proposals, read_rows
    from r98e.adapter import compare
    from r88_trend_oracle import Warning, eligibility
    from r84_timestral5m_adapter import MODEL_SHA256
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d); snap = tmp/'candles.jsonl'; shutil.copyfile(candle_path, snap)
        a = audit(snap, calendar_path, calendar_sha, review_path, review_sha)
        base = dict(kind='R98F_FROZEN1', audit=a, qualification='HOLD', live_trading_authorized=False)
        if a['decision'] != 'OFFLINE_REPLAY_ELIGIBLE': return dict(base, decision='HOLD', reason='UPSTREAM_HOLD')
        with snap.open() as f: h = json.loads(next(f))
        venue, symbol, contract, start, end = a['identity']; span=h['span_ms']; scale=h['price_scale']; age=h['max_age_ms']; paired=h['paired']
        check(native_pin['kind']=='R98F_NATIVE_PIN1' and native_pin['identity']==a['identity'] and native_pin['candle_sha256']==a['candle_sha256'] and native_pin['review_sha256']==review_sha and native_pin['price_scale']==scale and native_pin['paired'] is paired, 'native pin binding')
        factor = warning_factory(oracle, a, MODEL_SHA256, latency_ms, Warning, eligibility)
        streams = {s:open_stream(root,venue,symbol,contract,s) for s in ('bid','ask')}
        check(all(s.stream.price_scale==scale for s in streams.values()), 'native scale mismatch')
        if paired: check_pairs(streams['bid'],streams['ask'],start,end,span)
        paths = {s:tmp/(s+'.bin') for s in streams}; pins = native_pin['side_sha256']
        counts = {s:freeze_side(v.replay(start,end,span),paths[s],start,end,pins[s]) for s,v in streams.items()}
        def side(s): return frozen_rows(paths[s],pins[s])
        rebuilt = candle_digest(h,candles(side('bid'),side('ask'),start,end,age,scale,paired),FRAMES)
        check(rebuilt==a['candle_sha256'], 'frozen native candle mismatch')
        def event_factory(): return events(side('bid'),side('ask'),start,end,paired)
        result = compare(list(proposals(read_rows(snap))),list(contexts(read_rows(snap))),event_factory,factor,spec,a['identity'],scale,age,paired,cost)
        check(all(sha(paths[s])==pins[s] for s in paths), 'frozen side modified during comparison')
        return dict(base,decision=result['decision'],native_counts=counts,native_side_sha256=pins,assumed_inference_latency_ms=latency_ms,account_comparison=result)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('root','candles','calendar','calendar-sha','review','review-sha','oracle','oracle-sha','spec','spec-sha','native-pin','native-pin-sha','output'):p.add_argument('--'+k,required=True)
    p.add_argument('--latency-ms',type=int,required=True);p.add_argument('--cost-bps',type=float,default=5.);a=p.parse_args()
    r=run(a.root,a.candles,a.calendar,a.calendar_sha,a.review,a.review_sha,pin(a.oracle,a.oracle_sha),pin(a.spec,a.spec_sha),pin(a.native_pin,a.native_pin_sha),a.latency_ms,a.cost_bps)
    r['artifact_sha256']={k:getattr(a,k+'_sha') for k in ('oracle','spec','native_pin')}
    with Path(a.output).open('x') as f:json.dump(r,f,indent=2,allow_nan=False);f.write('\n')
    print(r['decision']);raise SystemExit(2 if r['decision']=='HOLD' else 0)
