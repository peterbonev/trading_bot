#ifndef A4_TRAINING_H
#define A4_TRAINING_H
#include <math.h>
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#define A4T_FRAMES 5
#define A4T_SLOTS 60
#define A4T_FEATURES 6
#define A4T_TEACHERS 11
#define A4T_WIDTH 64
#define A4T_CANDIDATES 64
/* Offline contract v1. UTC close timestamps in epoch minutes. */
static const unsigned a4t_minutes[5]={1,5,15,30,60};
typedef struct {uint64_t t;double o,h,l,c;} a4t_bar;
typedef struct {uint64_t origin;double v[5][60][6];unsigned char mask[5][60];} a4t_tensor;
static inline int a4t_bar_ok(a4t_bar b){return b.t&&isfinite(b.o)&&isfinite(b.h)&&isfinite(b.l)&&isfinite(b.c)&&b.l>0&&b.l<=fmin(b.o,b.c)&&b.h>=fmax(b.o,b.c);}
/* Exactly one complete UTC-aligned H1 window plus its preceding M1 close. */
static inline int a4t_build(const a4t_bar b[61],a4t_tensor *out){
 if(!b||!out||b[60].t%60)return 0;
 for(int i=0;i<61;i++)if(!a4t_bar_ok(b[i])||(i&&(b[i].t<=b[i-1].t||b[i].t-b[i-1].t!=1)))return 0;
 a4t_tensor z={0};z.origin=b[60].t;
 for(int f=0;f<5;f++){unsigned d=a4t_minutes[f];for(unsigned j=0;j<60/d;j++){
  unsigned a=1+j*d,e=a+d-1;double hi=b[a].h,lo=b[a].l,rv=0;
  for(unsigned k=a;k<=e;k++){hi=fmax(hi,b[k].h);lo=fmin(lo,b[k].l);double r=10000*(log(b[k].c)-log(b[k-1].c));rv+=r*r;}
  double o=log(b[a].o),c=log(b[e].c),h=log(hi),l=log(lo);double *v=z.v[f][j];
  v[0]=10000*(c-log(b[a-1].c));v[1]=10000*(c-o);v[2]=10000*(h-l);v[3]=10000*(h-fmax(o,c));v[4]=10000*(fmin(o,c)-l);v[5]=rv/d;
  for(int k=0;k<6;k++)if(!isfinite(v[k]))return 0;
  z.mask[f][j]=1;
 }}*out=z;return 1;
}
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
