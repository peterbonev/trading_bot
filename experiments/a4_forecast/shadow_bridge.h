#ifndef A4_SHADOW_BRIDGE_H
#define A4_SHADOW_BRIDGE_H
#include "model_gate.h"
/* R180 snapshot gate, UTC epoch minutes. Snapshot production remains external. */
static const unsigned a4b_steps[5]={1,5,15,60,240};
typedef struct {uint64_t at,count;unsigned complete,pivot_valid;int regime,di;unsigned r,s;double close,macd,roc,rsi,adx,momentum,atr,lower,upper,levels[7];} a4b_frame;
typedef struct {uint64_t at;double price;a4b_frame f[5];} a4b_snapshot;
typedef struct {int direction;double entry,stop,target;uint64_t origin;unsigned shadow_only;} a4b_plan;
static inline int a4b_pos(double x){return isfinite(x)&&x>0;}
static inline int a4b_direction(const a4b_snapshot *e){
 if(!e||!e->at||e->at%15||!a4b_pos(e->price))return 0;
 for(unsigned i=0;i<5;i++){const a4b_frame *x=e->f+i;if(x->complete!=1||x->pivot_valid!=1||x->count<50||!x->at||x->at!=e->at/a4b_steps[i]*a4b_steps[i])return 0;}
 int d=e->f[4].regime;if(d!=1&&d!=-1)return 0;const a4b_frame *h=e->f+3,*m=e->f+2;
 if(h->regime!=d||m->regime!=d||!isfinite(h->lower)||!isfinite(h->upper)||h->lower>=e->price||h->upper<=e->price)return 0;
 for(unsigned i=2;i<=3;i++)if(!isfinite(e->f[i].rsi)||e->f[i].rsi<0||e->f[i].rsi>100)return 0;
 unsigned t4=d==1?e->f[4].r:e->f[4].s,t1=d==1?h->r:h->s,t15=d==1?m->r:m->s;if(t4<1||t4>3||t1<1||t1>3||t15<2||t15>3)return 0;
 for(unsigned i=1;i<=3;i++){const a4b_frame *x=e->f+i;if(!isfinite(x->macd)||!isfinite(x->roc)||!isfinite(x->rsi)||!isfinite(x->adx)||!isfinite(x->momentum)||x->macd*d<=0||x->roc*d<=0||x->di!=d||x->adx<20||x->momentum*d<=0)return 0;}
 const a4b_frame *x=e->f;if(!isfinite(x->lower)||!isfinite(x->upper)||!a4b_pos(x->close)||x->close<=x->lower||x->close>=x->upper)return 0;return d;
}
static inline int a4b_geometry(const a4b_snapshot *e,double bid,double ask,a4b_plan *out){
 int d=a4b_direction(e);if(!d||!out||!a4b_pos(bid)||!a4b_pos(ask)||ask<bid)return 0;const a4b_frame *h=e->f+3;double entry=d==1?ask:bid,exit=d==1?bid:ask;
 if(!a4b_pos(h->atr)||!a4b_pos(h->lower)||!a4b_pos(h->upper)||entry<=h->lower||entry>=h->upper)return 0;
 double anchor=0,dist=INFINITY,target=d==1?h->upper:h->lower;for(unsigned i=2;i<=4;i++)for(unsigned j=0;j<7;j++){double x=e->f[i].levels[j];if(!a4b_pos(x))continue;double z=d*(entry-x);if(d*(exit-x)>=.25*h->atr&&z<=2.5*h->atr&&z<dist){dist=z;anchor=x;}if(d*(x-entry)>0&&d*(x-target)<0)target=x;}
 if(!anchor)return 0;double stop=d==1?fmax(h->lower,anchor-.1*h->atr):fmin(h->upper,anchor+.1*h->atr);if(!a4b_pos(stop)||!a4b_pos(target)||d*(exit-stop)<=0||d*(target-entry)<=0||d*(target-entry)<d*(entry-stop))return 0;
 *out=(a4b_plan){d,entry,stop,target,e->at,1};return 1;
}
/* The NN may veto only; never choose the side, size or protection. The H1
 * student ABI restricts decisions to H1 boundaries; M15-only signals held. */
static inline int a4b_shadow(const a4n_router *r,const a4g_model *m,a4n_key k,const a4t_tensor *t,const a4b_snapshot *e,uint64_t quote_at,double bid,double ask,uint64_t ttl,double margin,a4g_lookup lookup,void *ctx,a4b_plan *out){
 if(r&&(r->halted||r->losses>=3))return A4N_FLATTEN;
 if(!out||!t||!e||e->at!=t->origin||quote_at!=e->at||!a4n_key_ok(k)||(k.instrument<2&&k.regime!=2))return A4N_REJECT;
 a4b_plan p;if(!a4b_geometry(e,bid,ask,&p)||p.direction!=(k.side==0?1:-1))return A4N_REJECT;
 int rc=a4g_route(r,m,k,t,ttl,margin,lookup,ctx);if(rc==A4N_ACCEPT)*out=p;return rc;
}
#endif
