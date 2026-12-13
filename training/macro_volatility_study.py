"""Offline predeclared macro-event matched-control diagnostics (no training)."""
import hashlib
import json
import math
from collections import defaultdict
from bigdata_vintages import load
from external_research_feeds import need, integer, real

ARMS=('fixed','pc_only','mbv_only','combined')
MINUTE=60000
HOUR=3600000
DAY=24*HOUR

def pin(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()

def valid(x):
    return type(x) is str and len(x)==64 and all(c in '0123456789abcdef' for c in x)

def split_of(p,d,t,z):
    for name,a,b in (('train',p['start'],p['train_end']),
                     ('calibration',p['train_end']+p['embargo'],p['calibration_end']),
                     ('test',p['calibration_end']+p['embargo'],p['end'])):
        if a<=d<t<z<b:return name
    return None

def context(root,review,t,w,age,countries):
    """Only a separately reviewed, fresh, complete snapshot can prove quiet.
    The review digest is a trust input, not a provider signature.
    """
    if review is None:return 'unknown'
    need(review['complete'] is True and valid(review['evidence_sha256']) and
         review['countries']==countries and review['start_ms']<=t-w and
         t+w<=review['end_ms'],'calendar review scope')
    x=load(root,review['capture_sha256'])
    need(x['source_id']==review['source_id'] and x['observed_ms']==review['observed_ms'],
         'calendar capture binding')
    if not 0<t-x['observed_ms']<=age:return 'unknown'
    rows=[r for r in x['rows'] if r['country'] in countries and r['impact']>=2 and
          t-w<=r['event_ms']<t+w]
    pre=any(r['event_ms']>=t for r in rows)
    post=any(r['event_ms']<t and r['actual'] is not None for r in rows)
    pending=any(r['event_ms']<t and r['actual'] is None for r in rows)
    if pending:return 'pending'
    if pre and post:return 'both'
    return 'pre' if pre else 'post' if post else 'quiet'

def prepare(manifest,partition,threshold,policy,roster,reviews,root):
    """Freeze matching without reading settlement outcomes. Existing native
    candidate and manifest digests are retained; side must be in original roster.
    Train is descriptive only and deliberately excluded from matching.
    """
    p=partition
    need(set(p)=={'start','train_end','calibration_end','end','embargo'} and
         all(integer(p[k]) for k in ('start','train_end','calibration_end','end')) and
         type(p['embargo']) is int and p['embargo']>=0 and
         p['start']<p['train_end'] and p['train_end']+p['embargo']<p['calibration_end'] and
         p['calibration_end']+p['embargo']<p['end'],'partition')
    pp=pin(dict(schema='TBPURGED01',**p));mp=pin(manifest);tp=pin(threshold)
    need(manifest['schema']=='TBMULTICORPUS01' and manifest['status']=='STRUCTURAL_PASS' and
         manifest['partition_sha256']==pp and manifest['start']<=p['start']<p['end']<=manifest['end'] and
         threshold['schema']=='TBVOL01' and threshold['partition_sha256']==pp and
         threshold['reference_sha256']==mp and threshold['symbol']==manifest['symbol'] and
         threshold['basis']==manifest['basis'] and threshold['fit_end']==p['train_end'] and
         integer(threshold['window']) and real(threshold['low']) and real(threshold['high']) and
         0<=threshold['low']<threshold['high'],'volatility scope')
    need(set(policy)=={'window_ms','max_age_ms','max_distance_ms','score_tolerance','countries','min_pairs','min_days'} and
         all(integer(policy[k]) for k in ('window_ms','max_age_ms','max_distance_ms','min_pairs','min_days')) and
         real(policy['score_tolerance']) and policy['score_tolerance']>=0 and
         policy['countries']==sorted(set(policy['countries'])) and bool(policy['countries']) and
         set(policy['countries'])<={'US','EMU','GB'},'study policy')
    need(type(roster) is list and bool(roster) and type(reviews) is dict,'roster')
    candidates={};origins=set();seqs=set();configs=set();comparisons=set()
    for c in roster:
        k=pin(c);t=c['entry_ms'];z=c['deadline_ms'];d=c['dependency'];o=c['origin']
        need(k not in candidates and c['manifest_sha256']==mp and
             integer(c['entry_sequence']) and c['entry_sequence']<=manifest['count'] and
             c['entry_sequence'] not in seqs and o not in origins and
             all(integer(x) for x in (t,z,d,o,c['deadline'],c['vol_dependency'])) and
             t<z and o==t//MINUTE and c['deadline']==(z+MINUTE-1)//MINUTE and
             d<=c['vol_dependency'] and o-c['vol_dependency']==threshold['window'] and
             c['threshold_sha256']==tp and all(valid(c[x]) for x in ('replay_config_sha256','segment_sha256','comparison_policy_sha256')) and
             c['side'] in ('LONG','SHORT') and real(c['volatility']) and c['volatility']>=0,'candidate binding')
        seqs.add(c['entry_sequence']);origins.add(o);configs.add(c['replay_config_sha256']);comparisons.add(c['comparison_policy_sha256'])
        split=split_of(p,d,o,c['deadline']);need(split is not None,'purged interval')
        v=c['volatility'];regime='low' if v<=threshold['low'] else 'high' if v>threshold['high'] else 'medium'
        state=context(root,reviews.get(k),t,policy['window_ms'],policy['max_age_ms'],policy['countries'])
        candidates[k]=dict(split=split,regime=regime,state=state,entry_ms=t,deadline_ms=z,
                           dependency_ms=d*MINUTE,score=v,side=c['side'])
    need(len(configs)==len(comparisons)==1 and set(reviews)<=set(candidates),'nonuniform replay or unexpected review')
    ordered=sorted(candidates,key=lambda k:(candidates[k]['entry_ms'],k))
    quiet=defaultdict(list);used=set();pairs=[];unmatched=[]
    for k in ordered:
        x=candidates[k]
        if x['split']=='train':continue
        group=(x['split'],x['regime'],x['side'],x['entry_ms']//HOUR%24)
        if x['state']=='quiet':quiet[group].append(k);continue
        if x['state'] not in ('pre','post'):continue
        choices=[]
        for j in quiet[group]:
            y=candidates[j];dist=x['entry_ms']-y['entry_ms'];delta=abs(x['score']-y['score'])
            if j not in used and y['deadline_ms']<x['dependency_ms'] and dist<=policy['max_distance_ms'] and delta<=policy['score_tolerance']:
                choices.append((delta,dist,j))
        if not choices:unmatched.append(k);continue
        j=min(choices)[2];used.add(j);pairs.append(dict(event=k,control=j))
    return dict(schema='TBMACROPLAN01',manifest_sha256=mp,partition_sha256=pp,threshold_sha256=tp,
                policy=policy,roster_sha256=pin(roster),reviews_sha256=pin(reviews),
                candidates=candidates,pairs=pairs,unmatched=unmatched,training_qualified=False)

def evaluate(plan,trusted_plan_sha256,roster,results):
    """Descriptive paired differences, not statistical independence or alpha.
    Missing/failed native settlements stay in the denominator.
    """
    need(plan['schema']=='TBMACROPLAN01' and pin(plan)==trusted_plan_sha256 and
         pin(roster)==plan['roster_sha256'],'frozen plan')
    by={pin(c):c for c in roster};need(set(by)==set(plan['candidates']),'plan roster')
    vals={};seen=set()
    for r in results:
        k=r['candidate_sha256'];c=by.get(k)
        need(c is not None and k not in seen and r['manifest_sha256']==c['manifest_sha256'] and
             r['entry_sequence']==c['entry_sequence'] and r['replay_config_sha256']==c['replay_config_sha256'] and
             r['segment_sha256']==c['segment_sha256'] and type(r['complete']) is bool and
             type(r['evidence_complete']) is bool,'settlement binding')
        seen.add(k)
        if not (r['complete'] and r['evidence_complete']):continue
        need(valid(r.get('native_receipt_sha256')) and len(r['result'])==4 and
             all(a['status']==1 and real(a['net_bps']) and integer(a['close_ms']) and
                 c['entry_ms']<=a['close_ms']<=c['deadline_ms'] for a in r['result']),'settlement evidence')
        vals[k]=[a['net_bps'] for a in r['result']]
    cells=defaultdict(lambda:dict(attempted=0,matched=0,complete=0,days=set(),differences=[]))
    for k in plan['unmatched']:
        x=plan['candidates'][k];cells[(x['split'],x['regime'],x['state'],x['side'])]['attempted']+=1
    for pair in plan['pairs']:
        k,j=pair['event'],pair['control'];x=plan['candidates'][k]
        g=cells[(x['split'],x['regime'],x['state'],x['side'])]
        g['attempted']+=1;g['matched']+=1
        if k not in vals or j not in vals:continue
        g['complete']+=1;g['days'].add(x['entry_ms']//DAY)
        g['differences'].append([a-b for a,b in zip(vals[k],vals[j])])
    rows=[]
    for key,g in sorted(cells.items()):
        n=g['complete'];days=len(g['days']);ds=g['differences']
        means={a:math.fsum(v[i] for v in ds)/n if n else None for i,a in enumerate(ARMS)}
        lift={a:math.fsum(v[i]-v[0] for v in ds)/n if n else None for i,a in enumerate(ARMS)}
        rows.append(dict(zip(('split','regime','event_state','side'),key),attempted=g['attempted'],
                         matched=g['matched'],complete=n,missing=g['matched']-n,unmatched=g['attempted']-g['matched'],
                         event_days=days,event_minus_control_bps=means,relative_to_fixed_bps=lift,
                         sample_eligible=n==g['attempted'] and n>=plan['policy']['min_pairs'] and days>=plan['policy']['min_days']))
    states=defaultdict(int)
    for x in plan['candidates'].values():states[x['split']+':'+x['state']]+=1
    return dict(schema='TBMACROSTUDY01',plan_sha256=trusted_plan_sha256,results_sha256=pin(results),
                states=dict(states),cells=rows,data_qualified=False,economic_qualified=False,production_qualified=False)
