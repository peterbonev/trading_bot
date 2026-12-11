#ifndef A4_HIERARCHY_H
#define A4_HIERARCHY_H
#include "model_gate.h"
#define A4H_LEVELS 5u
#define A4H_CAP 512u
/* Cumulative suffix: H1, +M30, +M15, +M5, +M1. Domain isolation at every level. */
static const unsigned a4h_start[5]={468,456,432,360,0};
typedef struct {unsigned char key[5][32];uint64_t origin;} a4h_proposal;
typedef struct {unsigned char key[32];uint64_t count,asof,invalidated;double min_net;} a4h_node;
typedef struct {a4h_node n[A4H_CAP];size_t used;uint64_t last_seq,last_time;} a4h_store;
static inline int a4h_make(a4n_key k,const a4t_tensor *t,a4h_proposal *out){
 if(!out||!a4n_key_ok(k))return 0;double raw[474];if(!a4g_flat(t,raw))return 0;
 a4h_proposal p={.origin=t->origin};unsigned char b[56+474*8];memcpy(b,"A4HIER01",8);unsigned a[5]={k.instrument,k.regime,k.side,k.horizon,k.action};for(unsigned i=0;i<5;i++)a4g_put(b+8+8*i,a[i]);
 for(unsigned l=0;l<4;l++){a4g_put(b+48,l);unsigned n=0;for(unsigned i=a4h_start[l];i<474;i++){double d=floor(raw[i]/(i%6==5?4.0:2.0));if(!isfinite(d)||d< -2147483648.0||d>2147483647.0)return 0;a4g_put(b+56+8*n++,(uint64_t)(int64_t)d);}if(!SHA256(b,56+8*n,p.key[l]))return 0;}
 if(!a4g_fingerprint(k,raw,p.key[4]))return 0;*out=p;return 1;
}
static inline int a4h_find(const a4h_store *s,const unsigned char k[32]){for(size_t i=0;i<s->used;i++)if(!memcmp(s->n[i].key,k,32))return (int)i;return -1;}
/* Reference single writer. Preflight all five levels before mutation; tombstones
 * prevent older overlapping positive trades from resurrecting invalidated evidence. */
static inline int a4h_settle(a4h_store *s,const a4h_proposal *p,uint64_t seq,uint64_t close,double net){
 if(!s||!p||s->used>A4H_CAP||!p->origin||close<=p->origin||close<s->last_time||seq<=s->last_seq||seq-s->last_seq!=1||!isfinite(net))return 0;
 int ix[5];size_t missing=0;for(unsigned l=0;l<5;l++){for(unsigned j=0;j<l;j++)if(!memcmp(p->key[j],p->key[l],32))return 0;ix[l]=a4h_find(s,p->key[l]);if(ix[l]<0)missing++;else if(net>0&&s->n[ix[l]].count==UINT64_MAX)return 0;}
 if(missing>A4H_CAP-s->used)return 0;
 for(unsigned l=0;l<5;l++){if(ix[l]<0){ix[l]=(int)s->used++;s->n[ix[l]]=(a4h_node){0};memcpy(s->n[ix[l]].key,p->key[l],32);}a4h_node *n=&s->n[ix[l]];
  if(net<=0){n->count=0;n->min_net=0;n->asof=0;n->invalidated=close;}
  else if(p->origin>n->invalidated){n->min_net=n->count?fmin(n->min_net,net):net;n->count++;n->asof=close;}}
 s->last_seq=seq;s->last_time=close;return 1;
}
/* Finest qualified level first; caller separately calibrates probability on ALL
 * outcomes and applies NN/risk gates. Positive-only counts are NOT probabilities. */
static inline int a4h_lookup(const a4h_store *s,const a4h_proposal *p,uint64_t ttl,uint64_t min_count,unsigned min_level,a4h_node *out){
 if(!s||!p||!out||!ttl||!min_count||min_level>=5||s->used>A4H_CAP||s->last_time>=p->origin)return -1;
 for(int l=4;l>=(int)min_level;l--){int i=a4h_find(s,p->key[l]);if(i>=0){const a4h_node *n=&s->n[i];if(n->count>=min_count&&n->asof<p->origin&&p->origin-n->asof<=ttl&&n->min_net>0){*out=*n;return l;}}}return -1;
}
#endif
