#include "registry_shadow.h"
#include <openssl/evp.h>
#include <stdlib.h>
struct tb_rs {tb_pr *registry;};
static void put(unsigned char *p,uint64_t x,unsigned n){for(unsigned i=0;i<n;i++)p[i]=(unsigned char)(x>>(8*i));}
int tb_rs_manifest_digest(uint64_t id,const tb_pr_row *rows,size_t seed,size_t n,size_t maxn,size_t maxp,unsigned char out[32]){
 if(!out)return 0;
 memset(out,0,32);if(!id||!rows||!seed||seed>n||n>maxn||!maxp||n>SIZE_MAX/sizeof *rows)return 0;
 EVP_MD_CTX *ctx=EVP_MD_CTX_new();if(!ctx)return 0;
 unsigned char b[1920]={0};memcpy(b,"A4RSM001",8);put(b+8,id,8);put(b+16,seed,8);put(b+24,n,8);put(b+32,maxn,8);put(b+40,maxp,8);
 int ok=EVP_DigestInit_ex(ctx,EVP_sha256(),NULL)==1&&EVP_DigestUpdate(ctx,b,48)==1;
 for(size_t i=0;ok&&i<n;i++){const tb_pr_row *r=rows+i;memset(b,0,sizeof b);put(b,r->domain,4);put(b+4,r->level,4);put(b+8,r->root,4);put(b+16,r->node,8);for(unsigned j=0;j<474;j++)put(b+24+4*j,(uint32_t)r->bins[j],4);ok=EVP_DigestUpdate(ctx,b,sizeof b)==1;}
 unsigned len=0;if(ok)ok=EVP_DigestFinal_ex(ctx,out,&len)==1&&len==32;EVP_MD_CTX_free(ctx);if(!ok)memset(out,0,32);return ok;
}
tb_rs *tb_rs_open(int dirfd,int create,uint64_t id,const tb_pr_row *rows,size_t seed,size_t n,size_t maxn,size_t maxp,const unsigned char pub[32],const unsigned char sig[64]){
 unsigned char d[32];if(!pub||!sig||!tb_rs_manifest_digest(id,rows,seed,n,maxn,maxp,d))return NULL;
 EVP_PKEY *key=EVP_PKEY_new_raw_public_key(EVP_PKEY_ED25519,NULL,pub,32);EVP_MD_CTX *ctx=EVP_MD_CTX_new();
 int ok=key&&ctx&&EVP_DigestVerifyInit(ctx,NULL,NULL,NULL,key)==1&&EVP_DigestVerify(ctx,sig,64,d,sizeof d)==1;EVP_MD_CTX_free(ctx);EVP_PKEY_free(key);if(!ok)return NULL;
 tb_rs *s=calloc(1,sizeof *s);if(!s)return NULL;s->registry=tb_pr_open_growing(dirfd,create,id,rows,seed,n,maxn,maxp);if(!s->registry){free(s);return NULL;}return s;
}
void tb_rs_close(tb_rs *s){if(s){tb_pr_close(s->registry);free(s);}}
int tb_rs_state(const tb_rs *s,tb_pl_status *out){return s&&tb_pr_state(s->registry,out);}
int tb_rs_reconcile(tb_rs *s,uint64_t e,uint64_t seq,uint64_t open){return s&&tb_pr_reconcile(s->registry,e,seq,open);}
int tb_rs_submit(tb_rs *s,const tb_rs_request *q,tb_rs_result *out){
 if(!out)return A4N_REJECT;
 *out=(tb_rs_result){0};tb_pl_status status;
 if(!s||!tb_rs_state(s,&status)||!tb_pr_admission(s->registry)||status.halted||status.losses>=3||(q&&q->account&&q->account->halted))return A4N_FLATTEN;
 if(!q||status.open||status.proposals==UINT64_MAX||!q->observer||!q->account||!q->model||!q->min_contiguous||!q->max_quote_age_ms||!tb_quote_fresh(&q->quote,q->now_ms,q->max_quote_age_ms))return A4N_REJECT;
 uint64_t now=q->now_ms/60000;if(!now||now%60||q->observer->indicators.last!=now||q->quote.timestamp_ms/60000!=now)return A4N_REJECT;
 tb_bar b[61];a4t_bar bars[61];a4t_tensor t;a4b_snapshot snap;a4b_plan plan;a4p_order order;
 if(!tb_observer_bars(q->observer,60,b,61)||!tb_observed_snapshot(q->observer,q->min_contiguous,&snap))return A4N_REJECT;
 for(unsigned i=0;i<61;i++)bars[i]=(a4t_bar){b[i].t,b[i].o,b[i].h,b[i].l,b[i].c};
 if(!a4t_build(bars,&t)||t.origin!=now||!a4b_geometry(&snap,q->quote.bid,q->quote.ask,&plan)||!a4p_size(q->account,q->policy,q->contract,q->key,&plan,now,&order))return A4N_REJECT;
 double margin=(q->account->used_margin+q->account->reserved_margin+order.margin)/q->account->equity;
 int rc=tb_pr_nn_route(s->registry,q->model,q->key,&t,q->evidence_ttl_min,margin,q->cal);if(rc!=A4N_ACCEPT)return rc;
 uint64_t id=status.proposals+1;if(!tb_pr_propose(s->registry,id,q->model->generation,q->key,&t))return tb_pr_admission(s->registry)?A4N_REJECT:A4N_FLATTEN;
 *out=(tb_rs_result){id,now,q->model->generation,order};return A4N_ACCEPT;
}
int tb_rs_settle(tb_rs *s,uint64_t id,uint64_t seq,uint64_t close,double net){return s&&tb_pr_settle(s->registry,id,seq,close,net);}
