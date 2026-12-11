#ifndef A4_TRAINING_H
#define A4_TRAINING_H
#include "market_tensor.h"
#include <string.h>
#define A4T_TEACHERS 11
#define A4T_WIDTH 64
#define A4T_CANDIDATES 64
/* ARIMA(1,1,0) reference teacher: AR(1) with intercept on log-bps returns.
 * Fit only contiguous pairs from the frozen prefix; do not call in runtime. */
typedef struct {uint64_t fit_end;unsigned cadence;size_t pairs;double intercept,phi;} a4t_arima;
static inline int a4t_arima_fit(const uint64_t *t,const double *r,size_t n,unsigned cadence,a4t_arima *out){
 if(!t||!r||!out||n<61||!cadence||cadence>60)return 0;
 double sx=0,sy=0,xx=0,xy=0;size_t k=0;
 for(size_t i=0;i<n;i++){if(!t[i]||(i&&t[i]<=t[i-1])||isinf(r[i]))return 0;if(!i||t[i]-t[i-1]!=cadence||!isfinite(r[i])||!isfinite(r[i-1]))continue;double x=r[i-1],y=r[i];k++;double d=x-sx;sx+=d/k;sy+=(y-sy)/k;xx+=d*(x-sx);xy+=d*(y-sy);}
 if(k<60||!isfinite(xx)||xx<=1e-12||!isfinite(xy))return 0;
 double phi=xy/xx,c=sy-phi*sx;if(!isfinite(phi)||fabs(phi)>=1||!isfinite(c))return 0;
 *out=(a4t_arima){t[n-1],cadence,k,c,phi};return 1;
}
static inline int a4t_arima_forecast(const a4t_arima *m,uint64_t origin,double last,unsigned steps,double *out){
 if(!m||!out||!m->fit_end||m->fit_end>=origin||!m->cadence||m->cadence>60||m->pairs<60||!isfinite(last)||!isfinite(m->phi)||fabs(m->phi)>=1||!isfinite(m->intercept)||!steps||steps>60)return 0;
 double sum=0;for(unsigned i=0;i<steps;i++){last=m->intercept+m->phi*last;sum+=last;}if(!isfinite(sum))return 0;
 *out=sum;return 1;
}
/* Teacher values are separate from student runtime features. Source IDs
 * ARIMA,HAR,GARCH,GJR,EGARCH,HMM,KALMAN,QUANTILE,VAR,PCA,GBDT. */
typedef struct {uint64_t origin,fit_end;unsigned id,width;double value[A4T_WIDTH];} a4t_evidence;
typedef struct {uint64_t origin;unsigned present;a4t_evidence source[A4T_TEACHERS];} a4t_teachers;
static inline int a4t_attach(a4t_teachers *s,const a4t_evidence *e){
 if(!s||!e||!s->origin||e->origin!=s->origin||!e->fit_end||e->fit_end>=e->origin||e->id>=A4T_TEACHERS||!e->width||e->width>A4T_WIDTH||(s->present&(1u<<e->id)))return 0;
 for(unsigned i=0;i<e->width;i++)if(!isfinite(e->value[i]))return 0;
 a4t_evidence z={0};z.origin=e->origin;z.fit_end=e->fit_end;z.id=e->id;z.width=e->width;memcpy(z.value,e->value,e->width*sizeof(double));s->source[e->id]=z;s->present|=1u<<e->id;return 1;
}
/* Candidate net outcomes must already be cost-adjusted, comparable on the
 * same equity basis, and produced by causal path replay. ID 0 = abstain. */
typedef struct {unsigned id,eligible;uint64_t origin,end;double net,margin;} a4t_candidate;
static inline int a4t_argmax(const a4t_candidate *c,size_t n,uint64_t origin,uint64_t fold_end,unsigned *label,double *net){
 if(!c||!label||!net||!n||n>A4T_CANDIDATES||!origin||fold_end<=origin)return 0;
 uint64_t seen=0;unsigned best=0;double gain=0;
 for(size_t i=0;i<n;i++){a4t_candidate a=c[i];if(!a.id||a.id>=64||(seen&(UINT64_C(1)<<a.id))||a.eligible>1||a.origin!=origin)return 0;seen|=UINT64_C(1)<<a.id;if(!a.eligible)continue;
  if(a.end<=origin||a.end>fold_end||!isfinite(a.net)||!isfinite(a.margin)||a.margin<0||a.margin>.35)return 0;
  if(a.net>gain||(a.net==gain&&gain>0&&a.id<best)){gain=a.net;best=a.id;}
 }*label=best;*net=gain;return 1;
}
#endif
