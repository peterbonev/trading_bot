#ifndef A4_TEACHERS_H
#define A4_TEACHERS_H
#include "corpus.h"
#include "forecast.h"
#include "asymmetric.h"
#include "hmm.h"
#include "wave.h"
#include "quantile.h"
#include "portfolio.h"
#include "gbdt.h"
/* Caller attests parameter cutoff, state freshness, exact feature schema and
 * causal construction. This interface cannot authenticate those assertions. */
static inline int a4e_put(a4c_record *r,unsigned id,uint64_t fit,uint64_t observed,const double *v){
 if(!r||!v||id>=11||observed!=r->tensor.origin||!fit||fit>=r->fold.begin)return 0;
 a4t_evidence e={0};e.id=id;e.fit_end=fit;e.origin=observed;e.width=a4c_width[id];memcpy(e.value,v,e.width*sizeof(double));return a4t_attach(&r->teachers,&e);
}
static inline int a4e_arima(a4c_record *r,const a4t_arima *m,uint64_t t,double last){double v;if(!r||!m||!m->cadence||r->horizon%m->cadence||!a4t_arima_forecast(m,t,last,r->horizon/m->cadence,&v))return 0;return a4e_put(r,0,m->fit_end,t,&v);}
static inline int a4e_har(a4c_record *r,uint64_t fit,uint64_t t,const double ret[60],const double b[5],double floor){double v;if(!ret||!b||!a4_har(ret,b,floor,&v))return 0;return a4e_put(r,1,fit,t,&v);}
/* GARCH states are the conditional variance before the latest M1 return. */
static inline int a4e_vol(a4c_record *r,unsigned id,uint64_t fit,uint64_t t,double prev,double ret,double anchor,double a,double b,double g){
 double n,v;int ok=0;if(!r)return 0;
 if(id==2&&g==0)ok=a4_garch(prev,ret,anchor,a,b,r->horizon,&n,&v);else if(id==3)ok=a4_gjr(prev,ret,anchor,a,b,g,r->horizon,&n,&v);else if(id==4)ok=a4_egarch(prev,ret,anchor,a,b,g,r->horizon,&n,&v);
 return ok&&a4e_put(r,id,fit,t,&v);
}
static inline int a4e_hmm(a4c_record *r,uint64_t fit,uint64_t t,unsigned cadence,const a4h_model *m,const a4h_filter *s){
 double v[10];if(!r||!s||!cadence||r->horizon%cadence||!a4h_forecast(m,s,r->horizon/cadence,v+3,v+6,v+7))return 0;memcpy(v,s->p,3*sizeof(double));return a4e_put(r,5,fit,t,v);
}
static inline int a4e_wave(a4c_record *r,uint64_t fit,const a4w_bank *s){double v[10];if(!s||s->ready!=31||s->updated!=31)return 0;for(int i=0;i<5;i++)if(!a4w_evidence(s->frame+i,v+2*i))return 0;return a4e_put(r,6,fit,s->last,v);}
static inline int a4e_quantile(a4c_record *r,uint64_t fit,uint64_t t,const a4q_model m[3],const double *const x[3]){double v[9];if(!m||!x)return 0;for(int i=0;i<3;i++)if(m[i].excursion!=(i!=0)||!a4q_predict(m+i,x[i],v+3*i))return 0;return a4e_put(r,7,fit,t,v);}
static inline int a4e_var(a4c_record *r,uint64_t fit,uint64_t t,const a4p_var *m,const double last[4]){double v[4];if(!r||!m||!m->cadence||r->horizon%m->cadence||!a4p_var_predict(m,last,r->horizon/m->cadence,v))return 0;return a4e_put(r,8,fit,t,v);}
static inline int a4e_pca(a4c_record *r,uint64_t fit,uint64_t t,const a4p_pca *m,const double w[4]){double v[5];if(!a4p_risk(m,w,v,v+1))return 0;return a4e_put(r,9,fit,t,v);}
static inline int a4e_gbdt(a4c_record *r,uint64_t fit,uint64_t t,const a4g_model *m,const double *x){double v;if(!a4g_predict(m,x,&v))return 0;return a4e_put(r,10,fit,t,&v);}
#endif
