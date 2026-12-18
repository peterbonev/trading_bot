#define _POSIX_C_SOURCE 200809L
#include "registry_shadow.h"
#include <openssl/evp.h>
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <fcntl.h>
#include <unistd.h>
static tb_observer observer;static a4g_model model;
static void feed(uint64_t end){for(uint64_t t=observer.indicators.last+1;t<=end;t++)assert(tb_observer_push(&observer,(tb_bar){t,100,100.1,99.9,100},t));}
/* Controlled indicator states exercise admission; not claimed market signals. */
static void fixture(void){for(unsigned f=0;f<6;f++){tb_indicators *x=&observer.indicators.frame[f].last;x->regime=x->di=1;x->macd=x->roc=x->momentum[0]=1;x->rsi=60;x->adx=25;x->atr=1;x->lower=96;x->upper=104;x->pivot_valid=1;double p[7]={99,98,99,102,97,96,95};memcpy(x->pivot,p,sizeof p);}}
static void tensor(a4t_tensor *t){tb_bar b[61];a4t_bar a[61];assert(tb_observer_bars(&observer,60,b,61));for(unsigned i=0;i<61;i++)a[i]=(a4t_bar){b[i].t,b[i].o,b[i].h,b[i].l,b[i].c};assert(a4t_build(a,t));}
int main(void){
 char dir[]="/tmp/tbrs-XXXXXX";assert(mkdtemp(dir));int fd=open(dir,O_RDONLY|O_DIRECTORY);assert(fd>=0);
 feed(120);a4t_tensor t;tensor(&t);tb_pr_row rows[15];a4n_key k={0,2,0,5,1};for(unsigned a=0;a<3;a++){k.action=a+1;assert(tb_pr_keys(k,&t,rows+5*a));for(unsigned l=0;l<5;l++){rows[a*5+l].root=10+a*5+l;rows[a*5+l].node=100+a*5+l;}}
 unsigned char private_key[32]={1},pub[32],sig[64],d[32],bad[64];size_t pn=32,sn=64;
 EVP_PKEY *key=EVP_PKEY_new_raw_private_key(EVP_PKEY_ED25519,NULL,private_key,32);EVP_MD_CTX *ctx=EVP_MD_CTX_new();assert(key&&ctx&&EVP_PKEY_get_raw_public_key(key,pub,&pn)==1&&pn==32);
 assert(tb_rs_manifest_digest(55,rows,15,15,100,1000,d)&&EVP_DigestSignInit(ctx,NULL,NULL,NULL,key)==1&&EVP_DigestSign(ctx,sig,&sn,d,32)==1&&sn==64);EVP_MD_CTX_free(ctx);EVP_PKEY_free(key);
 memcpy(bad,sig,64);bad[0]^=1;assert(!tb_rs_open(fd,1,55,rows,15,15,100,1000,pub,bad));assert(!tb_rs_open(fd,1,55,rows,15,15,99,1000,pub,sig));
 tb_rs *s=tb_rs_open(fd,1,55,rows,15,15,100,1000,pub,sig);assert(s&&tb_rs_reconcile(s,0,0,0));tb_rs_close(s);
 /* Bootstrap from isolated offline synthetic outcomes, not live orders. */
 tb_pr *p=tb_pr_open_growing(fd,0,55,rows,15,15,100,1000);assert(p&&tb_pr_reconcile(p,0,0,0));for(uint64_t id=1;id<=90;id++){k.action=(unsigned)((id-1)/30+1);t.origin=id*60+120;assert(tb_pr_propose(p,id,1,k,&t)&&tb_pr_settle(p,id,id,t.origin+1,.001));}tb_pr_close(p);
 feed(14400);fixture();model.id=a4n_id(k);model.generation=1;model.ready=1;model.fit_end=60;model.qualified_end=120;for(unsigned i=0;i<474;i++)model.scale[i]=1;model.w[A4N_PARAMS-10]=4;model.w[A4N_PARAMS-1]=.003;
 a4p_account a={.equity=10000,.free_margin=10000,.reconciled=1};a4p_policy policy={.total_margin_fraction=.35,.total_risk_fraction=.02,.trade_risk_fraction=.01};a4p_contract c={1,20,1,1,1,1};tb_pr_calibration cal={.generation=1,.asof=14000,.all_outcomes=100,.min_p=.9,.verified=1};
 tb_rs_request q={.observer=&observer,.min_contiguous=20,.model=&model,.cal=&cal,.max_quote_age_ms=1000,.evidence_ttl_min=20000,.account=&a,.policy=&policy,.contract=&c};tb_rs_result r;tb_pl_status st;
 s=tb_rs_open(fd,0,55,rows,15,15,100,1000,pub,sig);assert(s);assert(tb_rs_submit(s,&q,&r)==A4N_FLATTEN);assert(!tb_rs_reconcile(s,179,90,0));assert(tb_rs_reconcile(s,180,90,0));
 for(unsigned i=0;i<3;i++){uint64_t now=14400+60*i;feed(now);fixture();k.action=i+1;q.key=cal.key=k;q.now_ms=now*60000;q.quote=(tb_quote){q.now_ms,99.99,100.01};a.asof=now;a.session_end=now+60;policy.score_asof=now-1;
  q.quote.timestamp_ms--;assert(tb_rs_submit(s,&q,&r)==A4N_REJECT&&r.id==0);q.quote.timestamp_ms++;
  assert(tb_rs_submit(s,&q,&r)==A4N_ACCEPT&&r.id==91+i&&r.order.shadow_only&&r.order.qty>0&&r.generation==1);assert(tb_rs_state(s,&st)&&st.open==1);assert(tb_rs_submit(s,&q,&r)==A4N_REJECT&&r.id==0);
  if(!i){tb_rs_close(s);s=tb_rs_open(fd,0,55,rows,15,15,100,1000,pub,sig);assert(s&&!tb_rs_reconcile(s,181,90,0));assert(tb_rs_reconcile(s,181,90,1));assert(tb_rs_submit(s,&q,&r)==A4N_REJECT);}
  assert(tb_rs_settle(s,91+i,91+i,now+1,-.01));assert(tb_rs_settle(s,91+i,91+i,now+1,-.01));assert(tb_rs_state(s,&st)&&st.losses==i+1&&st.open==0);assert(tb_rs_submit(s,&q,&r)==(i==2?A4N_FLATTEN:A4N_REJECT));
 }
 assert(st.halted&&st.events==186&&st.settlements==93);tb_rs_close(s);s=tb_rs_open(fd,0,55,rows,15,15,100,1000,pub,sig);assert(s&&tb_rs_reconcile(s,186,93,0)&&tb_rs_submit(s,&q,&r)==A4N_FLATTEN);tb_rs_close(s);
 rows[0].node++;assert(!tb_rs_open(fd,0,55,rows,15,15,100,1000,pub,sig));assert(!unlinkat(fd,"profit-catalog.a4",0)&&!unlinkat(fd,"profit-ledger.a4",0));close(fd);assert(!rmdir(dir));puts("A168D PASS: signed catalog, native registry shadow admission, durable one-open guard, restart and three-loss halt");return 0;
}
