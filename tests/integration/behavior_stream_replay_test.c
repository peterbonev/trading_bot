#include "trading_bot/behavior_stream_replay.h"
#include <assert.h>
#include <math.h>
#include <string.h>
#include <stdio.h>
static tb_cal_observer observer;
static tb_mb_lifecycle initial;
static tb_mb_pair pair;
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
static void u(FILE *f,uint64_t x){unsigned char p[8];for(unsigned i=0;i<8;i++)p[i]=(unsigned char)(x>>(8*i));assert(fwrite(p,1,8,f)==8);}
static void d(FILE *f,double x){uint64_t bits;memcpy(&bits,&x,8);u(f,bits);}
static void row(FILE *f,uint64_t seq,uint64_t ms,double bid,double ask){u(f,seq);u(f,ms);d(f,bid);d(f,ask);}
static void run(unsigned side,unsigned bad){
 setup(side);
 FILE *f=tmpfile();assert(f);assert(fwrite("TBQSEQ01",1,8,f)==8);
 uint64_t t=origin*60000;
 row(f,1,t+50,99.999,100.001);
 row(f,2,t+100,side==1?99.998:100,side==1?100:100.002);
 row(f,3,t+100,99.999,100.001); /* strictly after entry by ordinal */
 row(f,4,t+60000,side==1?101:98.998,side==1?101.002:99);
 row(f,5,t+60000,side==1?101.01:98.988,side==1?101.012:98.99);
 if(bad==1)fputc(1,f);
 rewind(f);
 tb_qr_policy k={7,end*60000,60000,.001,.005,2,3,1};
 tb_pc_policy pc={1000,1000,500,.7,10,20,1};
 tb_mb_policy mp={1000,1000,500,10,20,.5,.5,10,1};
 tb_mb_stream_plan plan={origin,origin+2,2,bad==2?6:5,1,2,TB_QSEQ_MID};
 if(bad==3)plan.entry_sequence=1;
 tb_mb_pair_result r;memset(&r,0,sizeof r);r.complete=99;
 int ok=tb_mb_stream_run(f,&plan,&observer,&initial,&k,2,TB_QR_ACCEPT,50,&mp,0,0,&pc,&pair,&r);
 if(bad){assert(!ok&&r.complete==99&&!pair.ready);}
 else{
  assert(ok&&r.complete&&observer.calendar.book.last==origin+2);
  for(unsigned i=0;i<TB_MB_ARMS;i++){
   assert(r.result[i].reason==TB_QR_TARGET&&r.result[i].close_ms==t+60000);
   assert(pair.arm[i].execution.last_sequence==4&&r.delta_bps[i]==0);
   assert(pair.arm[i].settled&&!pair.arm[i].settlement.native_eligible);
  }
 }
 fclose(f);
}
int main(void){
 run(1,0);run(2,0);run(1,1);run(1,2);run(1,3);
 puts("Native binary stream -> completed M1 -> anchored four-arm replay");
 return 0;
}
