"""Regenerate technical ledger from native ticks, audit exits, replay accounts."""
import argparse,hashlib,json,sys,tempfile,shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'r97d'),str(ROOT/'r98b'),str(ROOT/'r97e')]
from bridge import normalize,audit_exits
from execution import run as reconstruct, read_rows, contexts, proposals, open_stream, check_pairs
from candles import events,build
from comparison import pin,validate
from r98b.run import run as compare_accounts
from r98b.margin import millis


def digest(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def native(root,h):
    v,s,c,a,b,span=(h[k] for k in ('venue','symbol','contract','start_ms','end_ms','span_ms'))
    x,y=(open_stream(root,v,s,c,k) for k in ('bid','ask'))
    if x.stream.price_scale!=h['price_scale'] or y.stream.price_scale!=h['price_scale']:raise ValueError('native scale mismatch')
    if h['paired']:check_pairs(x,y,a,b,span)
    yield from normalize(events(x.replay(a,b,span),y.replay(a,b,span),a,b,h['paired']),h['price_scale'],h['max_age_ms'],h['paired'])


def run(root,candles,calendar,calendar_sha,review,review_sha,oracle,spec,cost=5.):
    with tempfile.TemporaryDirectory() as d:
        snap=Path(d)/'candles.jsonl';shutil.copyfile(candles,snap)
        shadow=reconstruct(root,snap,calendar,calendar_sha,review,review_sha,cost)
        base=dict(kind='R98C_NATIVE1',qualification='HOLD',live_trading_authorized=False,audit=shadow['audit'])
        if shadow['decision']=='HOLD' or validate(shadow,oracle) is None:return dict(base,decision='HOLD',reason='UPSTREAM_HOLD')
        with snap.open() as f:h=json.loads(next(f))
        path=Path(d)/'quotes.jsonl';count=0
        with path.open('w') as f:
            f.write(json.dumps(dict(kind='R98B_PAIRED1',identity=shadow['audit']['identity'],candle_sha256=shadow['audit']['candle_sha256']))+'\n')
            for q in native(root,h):f.write(json.dumps(q,separators=(',',':'))+'\n');count+=1
        # Recheck candle equivalence after native export; it is not raw-sequence identity.
        rebuilt=Path(d)/'rebuilt.jsonl';build(root,h['venue'],h['symbol'],h['contract'],h['start_ms'],h['end_ms'],h['span_ms'],h['max_age_ms'],rebuilt)
        if digest(rebuilt)!=digest(snap):raise ValueError('native candle mismatch')
        ps=sorted(proposals(read_rows(snap)),key=lambda x:(x[0].at,x[1],x[0].ratio,x[0].direction));deadlines={}
        for r in shadow['raw_candidates']:
            e,s,f=ps[r['ci']]
            if s!=r['s'] or e.at!=r['signal_ms']:raise ValueError('proposal identity mismatch')
            deadlines[r['ci']]=millis(r['t'])+60000*(120 if s.endswith('_B') and f.adx>=25 else 60)
        def stream():
            with path.open() as f:
                next(f)
                for line in f:yield json.loads(line)
        verified=audit_exits(shadow['raw_candidates'],stream(),contexts(read_rows(snap)),deadlines)
        result=compare_accounts(shadow,oracle,spec,path)
        return dict(base,decision=result['decision'],native_quotes=count,quote_sha256=digest(path),verified_exits=verified,account_comparison=result)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('root','candles','calendar','calendar-sha','review','review-sha','oracle','oracle-sha','spec','spec-sha','output'):p.add_argument('--'+k,required=True)
    p.add_argument('--cost-bps',type=float,default=5.);a=p.parse_args()
    r=run(a.root,a.candles,a.calendar,a.calendar_sha,a.review,a.review_sha,pin(a.oracle,a.oracle_sha),pin(a.spec,a.spec_sha),a.cost_bps)
    with Path(a.output).open('x') as f:json.dump(r,f,indent=2,allow_nan=False);f.write('\n')
    print(r['decision']);raise SystemExit(2 if r['decision']=='HOLD' else 0)
