#define _POSIX_C_SOURCE 200809L
#include "shadow_runtime.h"
#include "hierarchy.h"
#include "replay_builder.h"
#include "simd_infer.h"
#include "settlement_journal.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
static a4g_model m;static a4g_node n;static a4h_store hs;static unsigned char bytes[A4G_BYTES];
static void putd(size_t offset,double d){uint64_t u;memcpy(&u,&d,8);a4g_put(bytes+offset,u);}
static int lookup(void *ctx,const unsigned char fp[32],a4g_node *out){(void)ctx;if(memcmp(fp,n.fp,32))return 0;*out=n;return 1;}
int main(void){
 char dir[]="/tmp/a4all-XXXXXX";assert(mkdtemp(dir));int fd=open(dir,O_RDONLY|O_DIRECTORY);assert(fd>=0);a4j j;assert(a4j_open(&j,fd,1));
 a4n_key k={0,2,0,5,1};memcpy(bytes,"A4NN0001",8);a4g_put(bytes+8,a4n_id(k));a4g_put(bytes+16,1);a4g_put(bytes+24,60);a4g_put(bytes+32,120);a4g_put(bytes+40,A4N_PARAMS);for(unsigned i=0;i<474;i++)putd(48+8*(474+i),1);putd(A4G_BYTES-80,4);putd(A4G_BYTES-8,.003);
 unsigned char digest[32];assert(SHA256(bytes,sizeof bytes,digest));assert(a4g_load(bytes,sizeof bytes,digest,a4n_id(k),1,240,&m));
 a4t_bar b[61];a4r_tick ticks[301];for(unsigned i=0;i<61;i++)b[i]=(a4t_bar){180+i,100,100.1,99.9,100};
 a4t_tensor t;assert(a4t_build(b,&t));double raw[474];assert(a4g_flat(&t,raw));assert(a4g_fingerprint(k,raw,n.fp));n.e=(a4n_evidence){k,180,30,1,.9,.001};
 a4n_model nm={m.w,A4N_PARAMS,m.id,m.fit_end,1};a4n_prediction p0,p1;assert(a4n_infer(&nm,k,240,raw,474,&p0)&&a4s_infer(&nm,k,240,raw,474,1,&p1));assert(fabs(p0.p-p1.p)<1e-12&&fabs(p0.net-p1.net)<1e-12);
 a4b_snapshot snap={.at=240,.price=100};for(unsigned i=0;i<5;i++){a4b_frame *x=snap.f+i;*x=(a4b_frame){.at=240,.count=50,.complete=1,.pivot_valid=1,.regime=1,.di=1,.r=2,.s=2,.close=100,.macd=1,.roc=1,.rsi=50,.adx=21,.momentum=1,.atr=1,.lower=96,.upper=104};x->levels[0]=99;x->levels[1]=102;}
 a4n_router r={0};a4b_plan plan;assert(a4b_shadow(&r,&m,k,&t,&snap,240,99.99,100.01,60,.35,lookup,NULL,&plan)==A4N_ACCEPT);
 a4p_account account={.equity=10000,.free_margin=10000,.asof=240,.session_end=300,.reconciled=1};a4p_policy policy={.total_margin_fraction=.35,.total_risk_fraction=.02,.trade_risk_fraction=.01,.score_asof=239};a4p_contract contract={1,20,1,1,1,1};a4p_order order;assert(a4p_size(&account,&policy,&contract,k,&plan,240,&order)&&order.shadow_only);
 tb_shadow_request req={.journal=&j,.model=&m,.key=k,.bars=b,.bar_count=61,.snapshot=&snap,.quote={240*60000,99.99,100.01},.now_ms=240*60000,.max_quote_age_ms=1000,.evidence_ttl_min=60,.account=&account,.policy=&policy,.contract=&contract,.lookup=lookup};
 tb_shadow_result result;assert(tb_shadow_evaluate(&req,&result)==A4N_ACCEPT&&result.order.shadow_only&&result.order.qty==order.qty&&!memcmp(result.fingerprint,n.fp,32));
 req.bar_count=60;assert(tb_shadow_evaluate(&req,&result)==A4N_REJECT&&result.order.qty==0);req.bar_count=61;
 req.quote.timestamp_ms--;assert(tb_shadow_evaluate(&req,&result)==A4N_REJECT);req.quote.timestamp_ms++;
 req.now_ms+=1001;assert(tb_shadow_evaluate(&req,&result)==A4N_REJECT);req.quote.timestamp_ms+=1;assert(tb_shadow_evaluate(&req,&result)==A4N_ACCEPT);req.now_ms-=1001;req.quote.timestamp_ms--;
 account.halted=1;assert(tb_shadow_evaluate(&req,&result)==A4N_FLATTEN);account.halted=0;
 j.blocked=1;assert(tb_shadow_evaluate(&req,&result)==A4N_FLATTEN);j.blocked=0;
 a4h_proposal hp;assert(a4h_make(k,&t,&hp)&&!memcmp(hp.key[4],n.fp,32));assert(a4j_propose(&j,1,240,hp.key[4]));
 for(unsigned i=0;i<301;i++){double x=100+.01*i;ticks[i]=(a4r_tick){240*60000+i*1000,1,x-.01,x+.01};}
 a4r_plan rp={1,1,order.stop,order.target,order.margin/account.equity,20,1,1};a4c_record record;assert(a4r_build(b,ticks,301,&rp,1,(a4c_fold){180,300,1},0,2,0,5,1000,NULL,&record));assert(record.gain>0&&record.label==1);
 uint64_t closed=record.c[0].end;assert(a4j_settle(&j,1,1,closed,record.gain)&&a4h_settle(&hs,&hp,1,closed,record.gain));assert(a4j_find(&j.s,hp.key[4])>=0);
 /* Three distinct, already admitted shadow proposals are reconciled on loss. */
 for(unsigned i=2;i<=4;i++)assert(a4j_propose(&j,i,closed+1,hp.key[4]));
 for(unsigned i=2;i<=4;i++){a4h_proposal loss=hp;loss.origin=closed+1;assert(a4j_settle(&j,i,i,closed+i,-.01)&&a4h_settle(&hs,&loss,i,closed+i,-.01));}
 assert(j.s.halted&&!a4j_admission_open(&j)&&a4j_find(&j.s,hp.key[4])<0);a4j_close(&j);assert(a4j_open(&j,fd,0)&&j.s.halted&&j.s.last_seq==4);r=(a4n_router){j.s.last_seq,j.s.losses,j.s.halted};assert(a4b_shadow(&r,&m,k,&t,&snap,240,99.99,100.01,60,.35,lookup,NULL,&plan)==A4N_FLATTEN);a4p_position pos={1,order.stop,order.target,order.deadline,1};assert(a4p_monitor(&pos,241,r.halted,100,100.02,98,104)==A4P_CLOSE);
 memcpy(bytes,"A4NNDV01",8);assert(SHA256(bytes,sizeof bytes,digest));assert(!a4g_load(bytes,sizeof bytes,digest,a4n_id(k),1,240,&m));
 a4j_close(&j);assert(!unlinkat(fd,"a4_settlement.jrn",0));close(fd);assert(!rmdir(dir));puts("A164 PASS: integrated shadow proposal, native inference, sizing, replay, recovery and emergency gate");
}
