#include "registry_router.h"
#include <limits.h>
int tb_pr_nn_route(const tb_pr *p,const a4g_model *m,a4n_key k,const a4t_tensor *t,uint64_t ttl,double margin,const tb_pr_calibration *cal){
 tb_pl_status s;
 if(!tb_pr_state(p,&s)||s.halted||s.losses>=3||!tb_pr_admission(p))return A4N_FLATTEN;
 if(!m||m->ready!=1||!m->generation||!t||!ttl||!a4n_key_ok(k)||m->id!=a4n_id(k)||!m->fit_end||m->qualified_end<=m->fit_end||m->qualified_end>=t->origin)return A4N_REJECT;
 if(!cal||cal->verified!=1||!a4n_same(k,cal->key)||cal->generation!=m->generation||cal->asof<m->qualified_end||cal->asof>=t->origin||t->origin-cal->asof>ttl||cal->all_outcomes<30||!isfinite(cal->min_p)||cal->min_p<0||cal->min_p>1)return A4N_REJECT;
 if(k.instrument<2&&k.regime!=2)return A4N_REJECT;
 tb_pl_evidence profit;
 if(tb_pr_lookup(p,k,t,ttl,30,4,&profit)!=4)return A4N_REJECT;
 double f[474];if(!a4g_flat(t,f))return A4N_REJECT;
 for(unsigned i=0;i<474;i++){if(!isfinite(m->mean[i])||!isfinite(m->scale[i])||m->scale[i]<=0)return A4N_REJECT;f[i]=(f[i]-m->mean[i])/m->scale[i];if(!isfinite(f[i]))return A4N_REJECT;}
 a4n_evidence e={k,profit.asof,profit.count>UINT_MAX?UINT_MAX:(unsigned)profit.count,1,cal->min_p,profit.min_net};
 a4n_model n={m->w,A4N_PARAMS,m->id,m->fit_end,1};a4n_router r={s.settlements,s.losses,s.halted};
 return a4n_route(&r,&n,k,t->origin,f,474,&e,margin);
}
