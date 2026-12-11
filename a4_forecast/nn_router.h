#ifndef A4_NN_ROUTER_H
#define A4_NN_ROUTER_H
#include <math.h>
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#define A4N_EXPERTS 24u
#define A4N_INPUT 541u
#define A4N_PARAMS 38506u
/* Reference ABI: 474 candle features, 4 horizon flags, 63 action flags.
 * Dense output-major rows with trailing bias; no teachers or labels at runtime. */
static const unsigned a4n_dims[7]={541,64,32,32,16,8,2};
typedef struct {unsigned instrument,regime,side,horizon,action;} a4n_key;
static inline int a4n_key_ok(a4n_key k){return k.instrument<4&&k.regime<3&&k.side<2&&(k.horizon==5||k.horizon==15||k.horizon==30||k.horizon==60)&&k.action>0&&k.action<64;}
static inline unsigned a4n_id(a4n_key k){return (k.instrument*3+k.regime)*2+k.side;}
static inline int a4n_same(a4n_key a,a4n_key b){return a.instrument==b.instrument&&a.regime==b.regime&&a.side==b.side&&a.horizon==b.horizon&&a.action==b.action;}
typedef struct {const double *w;size_t n;unsigned id;uint64_t fit_end;unsigned verified;} a4n_model;
typedef struct {double p,net;} a4n_prediction;
static inline size_t a4n_count(void){size_t n=0;for(unsigned i=0;i<6;i++)n+=(a4n_dims[i]+1u)*a4n_dims[i+1];return n;}
static inline int a4n_infer(const a4n_model *m,a4n_key k,uint64_t origin,const double *features,size_t n,a4n_prediction *out){
 if(!m||!features||!out||!a4n_key_ok(k)||!origin||origin%60||n!=474||m->verified!=1||m->id!=a4n_id(k)||!m->fit_end||m->fit_end>=origin||!m->w||m->n!=a4n_count())return 0;
 double x[A4N_INPUT]={0},a[64],b[64];for(size_t i=0;i<n;i++){if(!isfinite(features[i]))return 0;x[i]=features[i];}
 unsigned h=k.horizon==5?0:k.horizon==15?1:k.horizon==30?2:3;x[474+h]=1;x[478+k.action-1]=1;
 const double *in=x,*w=m->w;for(unsigned l=0;l<6;l++){double *z=l%2?b:a;unsigned ni=a4n_dims[l],no=a4n_dims[l+1];for(unsigned j=0;j<no;j++){double v=0;for(unsigned i=0;i<ni;i++)v+=in[i]*(*w++);v+=*w++;if(!isfinite(v))return 0;z[j]=l<5?fmax(0,v):v;}in=z;}
 double p=in[0]>=0?1/(1+exp(-in[0])):exp(in[0])/(1+exp(in[0]));*out=(a4n_prediction){p,in[1]};return 1;
}
/* HF-X snapshot is an external, authenticated read of profitable conditions.
 * Negative settlements invalidate the matching node outside this reference. */
typedef struct {a4n_key key;uint64_t asof;unsigned count,verified;double min_p,min_net;} a4n_evidence;
typedef struct {uint64_t last_close;unsigned losses,halted;} a4n_router;
enum {A4N_REJECT=0,A4N_ACCEPT=1,A4N_FLATTEN=2};
static inline int a4n_route(const a4n_router *r,const a4n_model *m,a4n_key k,uint64_t origin,const double *f,size_t n,const a4n_evidence *e,double margin_after){
 if(!r)return A4N_REJECT;
 if(r->halted||r->losses>=3)return A4N_FLATTEN;
 if(!a4n_key_ok(k)||!e||e->verified!=1||!a4n_same(k,e->key)||!e->asof||e->asof>=origin||e->count<30||!isfinite(e->min_p)||e->min_p<0||e->min_p>1||!isfinite(e->min_net)||e->min_net<=0||!isfinite(margin_after)||margin_after<0||margin_after>.35)return A4N_REJECT;
 /* Tighten threshold after losses; immutable verified weights are not trained online. */
 double pmin=e->min_p+.025*r->losses;double gain=e->min_net*(1+.25*r->losses);a4n_prediction p;
 if(!a4n_infer(m,k,origin,f,n,&p)||p.p<pmin||p.net<gain)return A4N_REJECT;
 return A4N_ACCEPT;
}
/* Caller supplies globally ordered, durable, contiguous settlement sequence.
 * Duplicate/replay ignored; gap or invalid net latches emergency HOLD. */
static inline int a4n_settle(a4n_router *r,uint64_t seq,double net){
 if(!r)return A4N_REJECT;
 if(r->halted)return A4N_FLATTEN;
 if(!seq||!isfinite(net)){r->halted=1;return A4N_FLATTEN;}
 if(seq<=r->last_close)return A4N_REJECT;
 if(seq-r->last_close!=1){r->halted=1;return A4N_FLATTEN;}
 r->last_close=seq;if(net>0)r->losses=0;else if(++r->losses>=3)r->halted=1;
 return r->halted?A4N_FLATTEN:A4N_REJECT;
}
#endif
