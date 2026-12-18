from train17 import *
from sklearn.metrics import roc_auc_score
GROUPS=[[0,1],[7],[2,3,4,5,6,8,9]]
QS=[.98,.985,.99,.993,.995,.9975,.999,1.]
FLOOR_Q=[None,.0025,.005,.01,.015,.02]
def utility(d,p):
 side=d['direction'];u=p['u'][:,:,3,:];return np.median(u[np.arange(len(side)),:,side],axis=1)
def mask(d,p,t,floor):
 return d['guard']&~(p['p']>=np.array(t)).any(1)&(utility(d,p)>=floor)
def report(d,a):return base_metrics(d,a,np.where(a,d['base'],0))
def old_lock():
 b=json.loads((BASE16/'results.json').read_text())['locked'];s=json.loads((BASE16/'comparison.json').read_text())['new_lock'];return b,s
def prep(ds,ps):
 rows=[]
 for d,p in zip(ds,ps):
  n=d['labels']==0;c=~n
  rows.append(dict(n=n,c=c,loss=c&(d['base']<0),collapse=d['labels']==8,base=d['base'],guard=d['guard'],u=utility(d,p),proba=p['p']))
 return rows
def calibration(ds,ps,safety_ref):
 env=prep(ds,ps)
 # Quantiles of normal scores in worst observed calibration environment, by family.
 thresholds={q:np.minimum(np.maximum.reduce([np.quantile(e['proba'][e['n']],q,axis=0) for e in env])+1e-6,1.00001) for q in QS}
 floor_dict={q:(-100. if q is None else float(min(np.quantile(e['u'][e['n']],q) for e in env))) for q in FLOOR_Q}
 pre=[{(gi,q):~(e['proba'][:,g]>=thresholds[q][g]).any(1) for gi,g in enumerate(GROUPS) for q in QS} for e in env]
 floor_masks=[{q:e['u']>=f for q,f in floor_dict.items()} for e in env]
 ref_u=[float(e['base'][e['n']].mean()) for e in env];out=[];counts=dict(total=0,coverage=0,economic=0,safety=0,joint=0)
 # 97% calibration buffer; held-out acceptance remains 95%.
 for a,b,c in itertools.product(QS,repeat=3):
  ts=np.empty(10);qs=(a,b,c)
  for q,g in zip(qs,GROUPS):ts[g]=thresholds[q][g]
  ma=[e['guard']&x[0,a]&x[1,b]&x[2,c] for e,x in zip(env,pre)]
  for fq,floor in floor_dict.items():
   counts['total']+=1
   A=[v&m[fq] for v,m in zip(ma,floor_masks)]
   coverage=[float(v[e['n']].mean()) for v,e in zip(A,env)]
   if min(coverage)<.97:continue
   counts['coverage']+=1
   econ=[float(np.mean(e['base'][e['n']]*v[e['n']])) for e,v in zip(env,A)]
   E=all(x>=y-1e-12 for x,y in zip(econ,ref_u));counts['economic']+=int(E)
   dis=[int((v&e['c']).sum()) for v,e in zip(A,env)]
   loss=[int((v&e['loss']).sum()) for v,e in zip(A,env)]
   collapse=[int((v&e['collapse']).sum()) for v,e in zip(A,env)]
   bad=sum(max(0,x-r['disaster_admissions'])+max(0,y-r['losing_disaster'])+max(0,z-r['collapse_admissions']) for x,y,z,r in zip(dis,loss,collapse,safety_ref))
   S=bad==0;counts['safety']+=int(S);counts['joint']+=int(S and E)
   out.append(dict(qs=qs,thresholds=ts.tolist(),floor_q=fq,floor=floor,coverage=coverage,normal_utility=econ,disaster=dis,loss=loss,collapse=collapse,economic=E,safety=S,violation=bad))
 assert out
 key=lambda v:(v['violation'],sum(v['loss']),sum(v['disaster']),sum(v['collapse']),-min(v['coverage']))
 J=[v for v in out if v['economic'] and v['safety']];S=[v for v in out if v['safety']];E=[v for v in out if v['economic']]
 safety=min(J or S or out,key=key);economic=min(J or E or out,key=lambda v:(not v['economic'],v['violation'],sum(v['loss']),sum(v['disaster']),-min(v['coverage'])))
 return dict(safety=safety,economic=economic,counts=counts)
def gates(m,ref,lim):
 return dict(coverage=m['normal_coverage']>=.95,economic=m['normal_utility']>=ref['normal_utility']-1e-12,safety=all(m[k]<=lim[k] for k in ['disaster_admissions','losing_disaster','collapse_admissions']))
def main():
 t=time.time();old=[load_model(BASE16/'weights'/f'{n}.f64') for n in NAMES[1:]];new=[load_model(P/'weights'/f'{n}.f64') for n in NAMES[1:]];anc=[load_model(R/f'round3_{n}.f64') for n in NAMES[1:]]
 broad,strict=old_lock()
 # Every calibration and final seed newly allocated, all labels used only in offline scoring.
 spec=[(False,False,False),(True,False,False),(True,True,False),(False,False,True),(True,False,True),(True,True,True)]
 def loadset(seed):return [newstream(seed+j,6600,*s) for j,s in enumerate(spec)]
 def refs(d,p,q):
  r=report(d,mask(d,p,broad['thresholds'],broad['floor']));strict_r=report(d,mask(d,p,strict['thresholds'],strict['floor']));original_r=original(d,q)
  # Do not let new policy increase any aggregate disaster/losing counts over broad DSE16,
  # nor weaken collapse protection relative to the strict DSE16 or original DSE8 selectors.
  lim={**r,'collapse_admissions':min(r['collapse_admissions'],strict_r['collapse_admissions'],original_r['collapse_admissions'])}
  return r,strict_r,original_r,lim
 ds=loadset(17021);o=[pred(old,d) for d in ds];n=[pred(new,d) for d in ds];a=[pred(anc,d) for d in ds]
 lim=[refs(d,p,q)[3] for d,p,q in zip(ds,o,a)]
 lock0=calibration(ds,o,lim);lock1=calibration(ds,n,lim);res=dict(calibration_origins=sum(len(d['labels']) for d in ds),old=lock0,new=lock1,calibration_limits=lim,tests=[]);(P/'policy_lock.json').write_text(json.dumps(res,indent=2));print('locked',lock0['counts'],lock1['counts'],flush=True)
 del ds,o,n,a
 for j,sp in enumerate(spec):
  seed=17031+j;d=newstream(seed,6600,*sp);o=pred(old,d);n=pred(new,d);a=pred(anc,d);r,s,original_r,lim=refs(d,o,a);row=dict(seed=seed,stress=sp[0],hard=sp[1],variant=sp[2],reference=reference(d),dse16_broad=r,dse16_strict=s,dse8_original=original_r,limit=lim,experts={})
  for name,p,lock in [('recalibrated16',o,lock0),('dse17',n,lock1)]:
   for which in ['safety','economic']:
    v=lock[which];m=report(d,mask(d,p,v['thresholds'],v['floor']));row[name+'_'+which]=m;row[name+'_'+which+'_gates']=gates(m,row['reference'],lim)
  for i,name in enumerate(NAMES[1:]):
   tar=d['labels']==i+1
   row['experts'][name]=dict(old_auc=float(roc_auc_score(tar,o['p'][:,i])),new_auc=float(roc_auc_score(tar,n['p'][:,i])),old_recall=float((o['p'][tar,i]>=lock0['safety']['thresholds'][i]).mean()),new_recall=float((n['p'][tar,i]>=lock1['safety']['thresholds'][i]).mean()),old_at_fixed_dse16=float((o['p'][tar,i]>=broad['thresholds'][i]).mean()),new_at_fixed_dse16=float((n['p'][tar,i]>=broad['thresholds'][i]).mean()),new_observable_recall=float((n['p'][tar&~d['hidden'],i]>=lock1['safety']['thresholds'][i]).mean()))
  res['tests'].append(row);print('test',seed,'safety',row['dse17_safety'],row['dse17_safety_gates'],'economic',row['dse17_economic_gates'],flush=True)
  np.savez_compressed(P/f'parity_{seed}.npz',x=d['x'][:32],out=np.stack([forward(m,d['x'][:32]) for m in new],axis=1),side=d['direction'][:32])
 res['test_origins']=sum(s['reference']['n']+s['reference']['disaster'] for s in res['tests']);res['elapsed']=time.time()-t;(P/'qualification_results.json').write_text(json.dumps(res,indent=2))
if __name__=='__main__':main()
