#ifndef A4_MODEL_GATE_H
#define A4_MODEL_GATE_H
#include "nn_router.h"
#include "market_tensor.h"
#include <float.h>
#include <openssl/sha.h>
#define A4G_FEATURES 474u
#define A4G_BYTES (8u+5u*8u+(2u*A4G_FEATURES+A4N_PARAMS)*8u)
_Static_assert(sizeof(double)==8 && DBL_MANT_DIG==53 && DBL_MAX_EXP==1024,"binary64 required");
typedef struct {double mean[A4G_FEATURES],scale[A4G_FEATURES],w[A4N_PARAMS];unsigned id,ready;uint64_t fit_end,qualified_end,generation;} a4g_model;
static inline uint64_t a4g_u64(const unsigned char *p){uint64_t u=0;for(unsigned i=0;i<8;i++)u|=(uint64_t)p[i]<<(8*i);return u;}
static inline void a4g_put(unsigned char *p,uint64_t u){for(unsigned i=0;i<8;i++)p[i]=(unsigned char)(u>>(8*i));}
static inline double a4g_double(const unsigned char *p){uint64_t u=a4g_u64(p);double d;memcpy(&d,&u,8);return d;}
/* Caller supplies trusted, independently qualified manifest digest and expected generation.
 * Output is unpublished staging storage; immutable once published by caller. */
static inline int a4g_load(const unsigned char *p,size_t n,const unsigned char digest[32],unsigned id,uint64_t generation,uint64_t origin,a4g_model *out){
 if(!out)return 0;
 out->ready=0;
 if(!p||!digest||n!=A4G_BYTES||id>=24||!generation||!origin||origin%60||memcmp(p,"A4NN0001",8))return 0;
 unsigned char actual[32];if(!SHA256(p,n,actual)||memcmp(actual,digest,32))return 0;
 uint64_t fit=a4g_u64(p+24),qualified=a4g_u64(p+32);
 if(a4g_u64(p+8)!=id||a4g_u64(p+16)!=generation||!fit||qualified<=fit||qualified>=origin||a4g_u64(p+40)!=A4N_PARAMS)return 0;
 p+=48;
 for(unsigned i=0;i<A4G_FEATURES;i++){double d=a4g_double(p+8*i);if(!isfinite(d))return 0;out->mean[i]=d;}p+=8*A4G_FEATURES;
 for(unsigned i=0;i<A4G_FEATURES;i++){double d=a4g_double(p+8*i);if(!isfinite(d)||d<=0)return 0;out->scale[i]=d;}p+=8*A4G_FEATURES;
 for(unsigned i=0;i<A4N_PARAMS;i++){double d=a4g_double(p+8*i);if(!isfinite(d))return 0;out->w[i]=d;}
 out->id=id;out->generation=generation;out->fit_end=fit;out->qualified_end=qualified;out->ready=1;return 1;
}
/* Exact A4CORP01 flatten; rejects noncanonical padding, invalid mask and NaNs. */
static inline int a4g_flat(const a4t_tensor *t,double out[A4G_FEATURES]){
 if(!t||!out||!t->origin||t->origin%60)return 0;
 unsigned n=0;for(unsigned f=0;f<5;f++)for(unsigned j=0;j<60;j++){unsigned valid=j<60/a4t_minutes[f];if(t->mask[f][j]!=valid)return 0;for(unsigned k=0;k<6;k++){double x=t->v[f][j][k];if(!isfinite(x)||(!valid&&x!=0))return 0;if(valid)out[n++]=x;}}
 return n==A4G_FEATURES;
}
/* HF-X key v1: raw market bins, independent of trained model normalization.
 * Full window exact bin match, not a nearest-neighbor method. */
static inline int a4g_fingerprint(a4n_key k,const double raw[A4G_FEATURES],unsigned char out[32]){
 if(!a4n_key_ok(k)||!raw||!out)return 0;
 unsigned char b[8+5*8+8*A4G_FEATURES];memcpy(b,"A4HF0001",8);unsigned a[5]={k.instrument,k.regime,k.side,k.horizon,k.action};
 for(unsigned i=0;i<5;i++)a4g_put(b+8+8*i,a[i]);
 for(unsigned i=0;i<A4G_FEATURES;i++){double d=floor(raw[i]/(i%6==5?4.0:2.0));if(!isfinite(d)||d< -2147483648.0||d>2147483647.0)return 0;a4g_put(b+48+8*i,(uint64_t)(int64_t)d);}
 return SHA256(b,sizeof b,out)!=NULL;
}
/* A read must return a currently active positive-only node and exact fingerprint. */
typedef struct {unsigned char fp[32];a4n_evidence e;} a4g_node;
typedef int (*a4g_lookup)(void *,const unsigned char [32],a4g_node *);
/* Commit is an external atomic compare-and-append: router checkpoint + settlement
 * audit + delete exact fingerprint on net<=0. Success means durable publication.
 * Adapter must deduplicate settlement identity and reconcile after failure/restart. */
typedef int (*a4g_commit)(void *,const a4n_router *,const a4n_router *,const unsigned char [32],uint64_t,double,unsigned);
static inline int a4g_route(const a4n_router *r,const a4g_model *m,a4n_key k,const a4t_tensor *t,uint64_t ttl,double margin,a4g_lookup lookup,void *ctx){
 if(!r)return A4N_REJECT;
 if(r->halted||r->losses>=3)return A4N_FLATTEN;
 if(!m||m->ready!=1||!t||!ttl||m->qualified_end>=t->origin||!a4n_key_ok(k)||m->id!=a4n_id(k)||!lookup)return A4N_REJECT;
 double f[A4G_FEATURES];unsigned char fp[32];a4g_node node={0};
 if(!a4g_flat(t,f)||!a4g_fingerprint(k,f,fp)||!lookup(ctx,fp,&node)||memcmp(fp,node.fp,32)||node.e.asof>=t->origin||t->origin-node.e.asof>ttl)return A4N_REJECT;
 for(unsigned i=0;i<A4G_FEATURES;i++){f[i]=(f[i]-m->mean[i])/m->scale[i];if(!isfinite(f[i]))return A4N_REJECT;}
 a4n_model n={m->w,A4N_PARAMS,m->id,m->fit_end,1};return a4n_route(r,&n,k,t->origin,f,A4G_FEATURES,&node.e,margin);
}
static inline int a4g_settle(a4n_router *r,uint64_t seq,double net,const unsigned char fp[32],a4g_commit commit,void *ctx){
 if(!r)return A4N_REJECT;
 if(r->halted)return A4N_FLATTEN;
 if(seq&&seq<=r->last_close)return A4N_REJECT;
 a4n_router next=*r;int action=a4n_settle(&next,seq,net);
 unsigned valid=seq&&isfinite(net)&&seq-r->last_close==1&&fp;
 if(!valid){next=*r;next.halted=1;action=A4N_FLATTEN;}
 /* invalid event logs no settlement or deletion; only durable halt. */
 if(!commit||!commit(ctx,r,&next,valid?fp:NULL,valid?seq:0,valid?net:0,valid&&net<=0)){r->halted=1;return A4N_FLATTEN;}
 *r=next;return action;
}
#endif
