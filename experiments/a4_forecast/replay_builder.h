#ifndef A4_REPLAY_BUILDER_H
#define A4_REPLAY_BUILDER_H
#include "corpus.h"
typedef struct {uint64_t ms,session;double bid,ask;} a4r_tick;
typedef struct {unsigned id,eligible;double stop,target,margin,leverage,fee_bps,slip_bps;} a4r_plan;
/* Exact endpoint, single session, strictly increasing executable-side quotes.
 * Input must be an independently frozen complete broker path. */
static inline int a4r_path(const a4r_tick *q,size_t n,uint64_t origin,unsigned horizon,uint64_t gap){
 if(!q||n<2||!origin||origin>UINT64_MAX/60000-horizon||!gap||!(horizon==5||horizon==15||horizon==30||horizon==60)||q[0].ms!=origin*60000||q[n-1].ms!=(origin+horizon)*60000||!q[0].session)return 0;
 for(size_t i=0;i<n;i++)if(q[i].session!=q[0].session||!isfinite(q[i].bid)||!isfinite(q[i].ask)||q[i].bid<=0||q[i].ask<q[i].bid||(i&&(q[i].ms<=q[i-1].ms||q[i].ms-q[i-1].ms>gap)))return 0;return 1;
}
static inline int a4r_outcome(const a4r_tick *q,size_t n,const a4r_plan *p,unsigned side,uint64_t origin,a4t_candidate *out){
 if(!q||n<2||!p||!out||side>1||!p->id||p->id>=64||p->eligible>1)return 0;
 a4t_candidate z={.id=p->id,.eligible=p->eligible,.origin=origin};if(!p->eligible){*out=z;return 1;}
 int d=side?-1:1;double entry=side?q[0].bid:q[0].ask,exit0=side?q[0].ask:q[0].bid;
 if(!isfinite(p->stop)||!isfinite(p->target)||p->stop<=0||p->target<=0||d*(exit0-p->stop)<=0||d*(p->target-entry)<=0||!isfinite(p->margin)||p->margin<=0||p->margin>.35||!isfinite(p->leverage)||p->leverage<1||p->leverage>100||!isfinite(p->fee_bps)||p->fee_bps<0||!isfinite(p->slip_bps)||p->slip_bps<0)return 0;
 size_t i=1;double x=0;for(;i<n;i++){x=side?q[i].ask:q[i].bid;if(d*(x-p->stop)<=0)break;if(d*(x-p->target)>=0){x=p->target;break;}}
 if(i==n)i=n-1;z.end=q[i].ms/60000+(q[i].ms%60000!=0);z.margin=p->margin;z.net=p->margin*p->leverage*(d*(x-entry)/entry-(p->fee_bps+p->slip_bps)/10000);if(!isfinite(z.net))return 0;*out=z;return 1;
}
/* Caller freezes causal plan geometry, regime, source manifest and fold before replay. */
static inline int a4r_build(const a4t_bar bars[61],const a4r_tick *q,size_t n,const a4r_plan *plans,size_t np,a4c_fold fold,unsigned instrument,unsigned regime,unsigned side,unsigned horizon,uint64_t gap,const a4t_teachers *teachers,a4c_record *out){
 if(!out||!plans||!np||np>63||instrument>=4||regime>=3||side>=2)return 0;a4c_record r={.fold=fold,.instrument=instrument,.regime=regime,.side=side,.horizon=horizon,.n=np};
 if(!a4t_build(bars,&r.tensor)||!a4r_path(q,n,r.tensor.origin,horizon,gap))return 0;r.teachers.origin=r.tensor.origin;if(teachers)r.teachers=*teachers;
 for(size_t i=0;i<np;i++){if(plans[i].eligible&&plans[i].leverage>(instrument<2?20:100))return 0;if(!a4r_outcome(q,n,plans+i,side,r.tensor.origin,r.c+i))return 0;}
 if(!a4t_argmax(r.c,r.n,r.tensor.origin,fold.end,&r.label,&r.gain)||!a4c_valid(&r))return 0;*out=r;return 1;
}
#endif
