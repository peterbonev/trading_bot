from train16 import *
def search(ds,ps,old):
 # Veto probabilities of critical families more aggressively; allocate independent
 # normal false-positive budgets, calibrated using only these datasets.
 pnorm=[p['p'][d['labels']==0] for d,p in zip(ds,ps)]
 qs=[.94,.96,.97,.98,.985,.99,.993,.995,.997,.999,1.]
 table={q:np.maximum.reduce([np.quantile(p,q,axis=0) for p in pnorm])+1e-6 for q in qs}
 rows=[]
 for q in [.985,.99,.993,.995,.997,.999,1.]:
  for cq in qs:
   if cq>q:continue
   for revq in [.98,.99,.995,1.]:
    t=table[q].copy();t[[4,7,8]]=table[cq][[4,7,8]];t[0]=table[revq][0]
    for floor in [-100.,-.35,-.2,-.1,-.05,0.,.05]:
     rr=[apply(d,p,t,floor) for d,p in zip(ds,ps)];ref=[reference(d) for d in ds];c=all(a['normal_coverage']>=.95 for a in rr);e=all(a['normal_utility']>=b['normal_utility'] for a,b in zip(rr,ref));safe=all(a['disaster_admissions']<=b['disaster_admissions'] and a['losing_disaster']<=b['losing_disaster'] and a['collapse_admissions']<=b['collapse_admissions'] for a,b in zip(rr,old));rows.append(dict(q=q,critical_q=cq,reversal_q=revq,thresholds=t.tolist(),floor=floor,coverage=c,economic=e,safety=safe,scores=rr))
 f=[r for r in rows if r['coverage']];j=[r for r in f if r['economic'] and r['safety']];s=[r for r in f if r['safety']];e=[r for r in f if r['economic']]
 key=lambda r:(sum(x['collapse_admissions'] for x in r['scores']),sum(x['losing_disaster'] for x in r['scores']),sum(x['disaster_admissions'] for x in r['scores']))
 sel=min(j or s or f or rows,key=key)
 return sel,dict(total=len(rows),coverage=len(f),economic=len(e),safety=len(s),joint=len(j))
def main():
 m0=[load_model(R/f'round3_{n}.f64') for n in NAMES[1:]];m=[load_model(P/'weights'/f'{n}.f64') for n in NAMES[1:]]
 ds=[fresh(16121,4400),fresh(16122,4400,True),fresh(16123,4400,True,True)]
 p0=[pred(m0,d) for d in ds];p=[pred(m,d) for d in ds];old=[original(d,z) for d,z in zip(ds,p0)]
 l0,c0=search(ds,p0,old);l,c=search(ds,p,old)
 res=dict(old_lock=l0,new_lock=l,old_calibration_counts=c0,new_calibration_counts=c,tests=[])
 (P/'comparison_lock.json').write_text(json.dumps(res,indent=2));print('locked',c0,c,flush=True)
 for seed,shift,hard in [(16131,False,False),(16132,True,False),(16133,True,True),(16134,False,True)]:
  d=fresh(seed,4400,shift,hard);x=pred(m0,d);y=pred(m,d);a=apply(d,x,np.array(l0['thresholds']),l0['floor']);b=apply(d,y,np.array(l['thresholds']),l['floor']);res['tests'].append(dict(seed=seed,stress=shift,hard=hard,reference=reference(d),predecessor=original(d,x),original_freeze=a,new_freeze=b));print(seed,a,b,flush=True)
  np.savez_compressed(P/f'comparison_parity_{seed}.npz',x=d['x'][:32],out=np.stack([forward(z,d['x'][:32]) for z in m],axis=1),side=d['direction'][:32])
 (P/'comparison.json').write_text(json.dumps(res,indent=2))
if __name__=='__main__':main()
