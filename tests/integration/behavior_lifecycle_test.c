#include "trading_bot/behavior_lifecycle.h"
#include <assert.h>
#include <math.h>
#include <string.h>
#include <stdio.h>
static tb_cal_observer observer;
static tb_cal_packet entries[3],targets[3][2],query;
static tb_mb_lifecycle arms[4],unknown,rejected;
static double mean[TB_ME2_NUMERIC],scale[TB_ME2_NUMERIC],weights[8][TB_ME2_WEIGHTS],pcw[TB_PC2_WEIGHTS];
static double price(uint64_t t){unsigned k=(unsigned)(t%20);return 100+.03*(k<=10?k:20-k);}
static tb_bar bar(uint64_t t,double c){return (tb_bar){t,c,c+.05,c-.05,c};}
static void push(uint64_t t,double c){assert(tb_cal_observer_push(&observer,bar(t,c),t));}
static void capture(tb_cal_packet *p){assert(tb_cal_observer_packet(&observer,50,p));}
static tb_pc_market market(uint64_t t){
 tb_indicators i;assert(tb_calendar_snapshot(&observer.calendar,0,&i));
 double c=observer.calendar.book.price;uint64_t ms=t*UINT64_C(60000);
 return (tb_pc_market){.quote={ms,c-.001,c+.001},.now_ms=ms,.band_origin=t,.lower=i.lower,.upper=i.upper,.tick=.001,.min_distance=.005,.fee_bps=1,.slip_bps=1};
}
int main(void){
 const uint64_t start=24000,end=76000,origin=75360;
 const tb_open_interval session={start,end};
 assert(tb_cal_observer_init(&observer,&session,1,start,end,7));
 tb_mb_analogue a[3]={0};
 for(uint64_t t=start+1;t<=origin;t++){
  push(t,price(t));
  for(unsigned j=0;j<3;j++){
   uint64_t at=74400+240*j;
   if(t==at){capture(entries+j);a[j]=(tb_mb_analogue){.source_id=1,.instrument_id=2,.session_end=end,.entry=entries+j,.reference=price(t)};}
   for(unsigned k=0;k<2;k++)if(t==at+(k?15:5)){capture(&targets[j][k]);a[j].future[k]=&targets[j][k];a[j].price[k]=price(t);}
  }
 }
 capture(&query);
 tb_mb_forecast_query fq={.capture_id=3,.source_id=1,.instrument_id=2,.generation=1,.fit_end=75000,.created_ms=origin*60000,.horizon=15,.session_end=end,.entry_digest={1},.entry=&query,.reference=price(origin)};
 tb_mb_analogue_policy ap={.max_distance=1,.neighbors=3};
 for(unsigned i=0;i<6;i++){ap.required[i]=UINT64_C(1)<<TB_R_ATR;ap.trailing_scale[i]=1e6;}
 for(unsigned i=0;i<55;i++)ap.ratio_scale[i]=1e6;
 for(unsigned i=0;i<18;i++)ap.calendar_scale[i]=1e6;
 tb_mb_binding binding={4,5,1,origin*60000+100,(origin+15)*60000,1,100.001,99,101};
 tb_mb_analogue_trace trace;
 assert(tb_mb_life_begin(&fq,a,3,&ap,&binding,&observer,TB_MB_FIXED,arms,&trace)==TB_MB_LIFE_READY);
 for(unsigned j=1;j<4;j++)assert(tb_mb_life_fork(arms,j,arms+j));
 assert(!tb_mb_life_fork(arms,TB_MB_FIXED,arms));
 assert(trace.count==3&&trace.origin[0]==74880);
 unsigned char before[TB_MB_BYTES],after[TB_MB_BYTES];assert(tb_mb_pack(&arms[0].benchmark,before,sizeof before));
 for(unsigned i=0;i<TB_ME2_NUMERIC;i++)scale[i]=1;
 tb_me_bank bank={.normalizer={mean,scale,TB_ME2_NUMERIC,75000,TB_ME2_ABI},.generation=1};
 for(unsigned i=0;i<8;i++)bank.model[i]=(tb_me_model){weights[i],TB_ME2_WEIGHTS,i,TB_ME2_ABI,1,75000};
 for(unsigned i=0;i<6;i++)bank.required[i]=1;
 tb_pc_model model={pcw,TB_PC2_WEIGHTS,1,75000,TB_PC2_ABI};
 tb_pc_policy pc={1000,1000,500,.7,10,20,1};
 tb_mb_policy mp={1000,1000,500,.5,1,.5,.5,10,1};
 tb_pc_position p[4];for(unsigned j=0;j<4;j++)p[j]=(tb_pc_position){5,1,binding.opened_ms,binding.deadline_ms,binding.opened_ms,1,1,binding.entry,binding.sl,binding.tp};
 for(unsigned k=1;k<=15;k++){
  uint64_t t=origin+k;double c=k==5?100.12:price(t);push(t,c);
  tb_pc_market q=market(t);
  for(unsigned j=0;j<4;j++){
   p[j].asof_ms=q.now_ms;tb_mb_route z;
   assert(tb_mb_life_step(arms+j,&observer,q.now_ms,50,&mp,&model,&bank,p+j,&q,&pc,&z));
   assert(!tb_mb_life_step(arms+j,&observer,q.now_ms,50,&mp,&model,&bank,p+j,&q,&pc,&z));
   if(k==15){assert(z.action==TB_MB_ROUTE_CLOSE&&z.guard.reason==TB_PC_DEADLINE);continue;}
   if(j==TB_MB_PC_ONLY||j==TB_MB_COMBINED)assert(z.pc_available);
   if(k==5&&(j==TB_MB_ONLY||j==TB_MB_COMBINED)){
    assert(z.action==TB_MB_ROUTE_PROTECT&&z.mbv.evidence_status==TB_MB_COMPARED&&arms[j].pending);
    assert(arms[j].revision==1&&arms[j].sl==binding.sl&&arms[j].last_compared==t);
    unknown=arms[j];rejected=arms[j];
    assert(tb_mb_life_ack(&unknown,TB_MB_ACK_UNKNOWN,q.now_ms+1,0,0,0)&&unknown.reconcile);
    assert(tb_mb_life_ack(&rejected,TB_MB_ACK_REJECT,q.now_ms+1,1,binding.sl,binding.tp)&&rejected.revision==1&&!rejected.pending);
    assert(!tb_mb_life_ack(arms+j,TB_MB_ACK_ACCEPT,z.mbv.valid_until_ms+1,2,z.mbv.sl,z.mbv.tp));
    assert(!tb_mb_life_ack(arms+j,TB_MB_ACK_ACCEPT,q.now_ms+1,3,z.mbv.sl,z.mbv.tp));
    assert(tb_mb_life_ack(arms+j,TB_MB_ACK_ACCEPT,q.now_ms+1,2,z.mbv.sl,z.mbv.tp));
    p[j].revision=2;p[j].sl=z.mbv.sl;p[j].tp=z.mbv.tp;
   }else assert(z.action==TB_MB_ROUTE_KEEP);
  }
  if(k==6){assert(!tb_mb_life_fork(arms,TB_MB_FIXED,&rejected));tb_mb_route z;assert(!tb_mb_life_step(&unknown,&observer,q.now_ms,50,&mp,&model,&bank,&p[3],&q,&pc,&z));}
 }
 for(unsigned j=0;j<4;j++){
  assert(tb_mb_pack(&arms[j].benchmark,after,sizeof after)&&!memcmp(before,after,sizeof before));
  tb_mb_execution e={.capture_id=3,.node_id=4,.position_id=5,.source_id=1,.instrument_id=2,.sequence=1,.opened_ms=binding.opened_ms,.closed_ms=binding.deadline_ms,.revision=p[j].revision,.accepted_updates=p[j].revision-1,.kind=TB_MB_EXEC_REPLAY,.side=1,.entry=binding.entry,.exit=price(origin+15)-.001,.qty=2,.cost_per_unit=.02};
  tb_mb_settlement z;unsigned char wire[TB_MB_SETTLEMENT_BYTES];
  assert(!tb_mb_life_finish(&unknown,&e,&z,wire,sizeof wire));
  assert(tb_mb_life_finish(arms+j,&e,&z,wire,sizeof wire)&&!z.native_eligible&&!z.learning_candidate&&!memcmp(wire,"TBMBSET1",8));
  assert(!tb_mb_life_finish(arms+j,&e,&z,wire,sizeof wire));
 }
 puts("MBV native lifecycle: four shadow arms, immutable benchmark, acknowledged revision, replay-only settlement");
 return 0;
}
