#include "trading_bot/behavior_paired_replay.h"
#include <assert.h>
#include <math.h>
#include <string.h>
#include <stdio.h>
static tb_cal_observer observer;
static tb_mb_lifecycle initial;
static tb_mb_pair pair;
static double mean[TB_ME2_NUMERIC],scale[TB_ME2_NUMERIC],weights[8][TB_ME2_WEIGHTS],pcw[TB_PC2_WEIGHTS];
static const uint64_t origin=38400,start=24000,end=40000;
static double price(uint64_t t){return 100+.01*(double)((int)(t%2)*2-1);}
static void push(uint64_t t){double x=price(t);assert(tb_cal_observer_push(&observer,(tb_bar){t,x,x+.05,x-.05,x},t));}
static void setup(unsigned side){
 static const tb_open_interval session={24000,40000};
 assert(tb_cal_observer_init(&observer,&session,1,start,end,7));
 for(uint64_t t=start+1;t<=origin;t++)push(t);
 tb_mb_forecast f={.capture_id=3,.source_id=1,.instrument_id=2,.generation=1,.fit_end=38000,.origin=origin,.created_ms=origin*60000,.horizon=15,.ratio_version=2,.calendar_id=7,.reference=price(origin),.entry_digest={1}};
 for(unsigned j=0;j<2;j++){
  f.knot[j].wall_minutes=f.knot[j].trading_minutes=j?15:5;
  f.knot[j].price=side==1?(tb_mb_interval){100,110,120}:(tb_mb_interval){-120,-110,-100};
  for(unsigned i=0;i<6;i++){f.knot[j].mask[i]=UINT64_C(1)<<TB_R_ATR;f.knot[j].ratio[i][TB_R_ATR]=(tb_mb_interval){1,2,3};}
 }
 tb_mb_binding b={4,5,1,origin*60000+100,(origin+15)*60000,side,100,side==1?99:101,side==1?101:99};
 initial=(tb_mb_lifecycle){0};assert(tb_mb_seal(&f,&b,&initial.benchmark));assert(tb_mb_replay_start(&initial.benchmark,&observer,&initial.clock));
 initial.revision=b.initial_revision;initial.sl=b.sl;initial.tp=b.tp;initial.mode=TB_MB_FIXED;initial.ready=1;initial.last_event=b.opened_ms;
}
static void run(unsigned side,unsigned ack,unsigned no_model){
 setup(side);
 tb_qr_policy k={7,end*60000,60000,.001,.005,2,3,1};assert(tb_mb_pair_begin(&pair,&initial,&k,2));
 for(unsigned i=0;i<TB_ME2_NUMERIC;i++)scale[i]=1;
 tb_me_bank bank={.normalizer={mean,scale,TB_ME2_NUMERIC,38000,TB_ME2_ABI},.generation=1};
 for(unsigned i=0;i<8;i++)bank.model[i]=(tb_me_model){weights[i],TB_ME2_WEIGHTS,i,TB_ME2_ABI,1,38000};
 for(unsigned i=0;i<6;i++)bank.required[i]=1;
 tb_pc_model model={pcw,TB_PC2_WEIGHTS,1,38000,TB_PC2_ABI};
 tb_pc_policy pc={1000,1000,500,.7,10,20,1};
 tb_mb_policy mp={1000,1000,500,10,20,.5,.5,10,1};
 tb_quote q={origin*60000+200,99.999,100.001};
 assert(tb_mb_pair_step(&pair,&observer,&q,7,0,ack,50,&mp,no_model?0:&model,&bank,&pc));
 assert(!tb_mb_pair_step(&pair,&observer,&q,7,0,ack,50,&mp,&model,&bank,&pc));
 for(unsigned j=1;j<=5;j++){
  push(origin+j);q.timestamp_ms=(origin+j)*60000;
  assert(tb_mb_pair_step(&pair,&observer,&q,7,0,ack,50,&mp,no_model?0:&model,&bank,&pc));
 }
 for(unsigned i=0;i<4;i++){
  const tb_mb_arm *a=&pair.arm[i];
  if(i<2)assert(a->execution.result.status==TB_QR_ACTIVE&&a->execution.result.updates==0);
  else if(ack==TB_QR_ACCEPT)assert(a->execution.result.status==TB_QR_ACTIVE&&a->execution.result.updates==1&&a->execution.position.revision==2&&a->coverage.mbv_compared==1);
  else if(ack==TB_QR_REJECT)assert(a->execution.result.status==TB_QR_ACTIVE&&a->execution.result.rejected==1&&a->execution.position.revision==1);
  else assert(a->execution.result.status==TB_QR_UNRESOLVED&&a->execution.result.reason==TB_QR_ACK_UNKNOWN);
 }
 /* Trigger amended TP between M1 observations, before an optional policy.
  * Other arms are halted on the same quote (unless unresolved). */
 q.timestamp_ms+=1000;
 if(side==1){q.bid=100.6;q.ask=100.602;}else{q.bid=99.398;q.ask=99.4;}
 assert(tb_mb_pair_step(&pair,&observer,&q,7,1,ack,50,&mp,&model,&bank,&pc));
 tb_mb_pair_result r;assert(tb_mb_pair_end(&pair,&r)&&!tb_mb_pair_end(&pair,&r));
 assert(r.complete==(ack!=TB_QR_UNKNOWN));
 assert(r.evidence_complete==(ack!=TB_QR_UNKNOWN&&!no_model));
 if(r.complete){
  assert(r.result[0].reason==TB_QR_HALT&&r.result[1].reason==TB_QR_HALT);
  assert(r.result[2].reason==(ack==TB_QR_ACCEPT?TB_QR_TARGET:TB_QR_HALT));
  assert(r.result[3].reason==r.result[2].reason);
  for(unsigned i=0;i<4;i++){assert(pair.arm[i].settled&&!pair.arm[i].settlement.native_eligible&&!pair.arm[i].settlement.learning_candidate);assert(isfinite(r.delta_bps[i]));}
 }
 unsigned char original[TB_MB_BYTES],copy[TB_MB_BYTES];assert(tb_mb_pack(&initial.benchmark,original,sizeof original));
 for(unsigned i=0;i<4;i++)assert(tb_mb_pack(&pair.arm[i].life.benchmark,copy,sizeof copy)&&!memcmp(original,copy,sizeof copy));
}
int main(void){
 run(1,TB_QR_ACCEPT,0);run(2,TB_QR_ACCEPT,0);run(1,TB_QR_REJECT,0);run(1,TB_QR_UNKNOWN,0);run(1,TB_QR_ACCEPT,1);
 puts("native paired replay: mirrored quote-level priority, four-arm acknowledgement, immutable benchmark and evidence coverage");
 return 0;
}
