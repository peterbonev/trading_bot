#include "trading_bot/dse18_evidence.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>

static const unsigned steps[TB_FRAMES]={1,5,15,30,60,240};
static const uint64_t core=(UINT64_C(1)<<TB_R_ATR)|(UINT64_C(1)<<TB_R_MACD)|(UINT64_C(1)<<TB_R_RSI)|(UINT64_C(1)<<TB_R_ROC)|(UINT64_C(1)<<TB_R_ADX)|(UINT64_C(1)<<TB_R_REGIME)|(UINT64_C(1)<<TB_R_DI)|(UINT64_C(1)<<TB_R_VELOCITY)|(UINT64_C(1)<<TB_R_ACCEL)|(UINT64_C(1)<<TB_R_VOL_CHANGE);
static tb_cal_observer observer;
static tb_cal_packet base;

static tb_bar bar(uint64_t t){double c=100.+.001*(double)t+.05*sin(.13*(double)t);return (tb_bar){t,c-.004,c+.006,c-.006,c};}
static void make_base(void){
 tb_open_interval open={0,14400};assert(tb_cal_observer_init(&observer,&open,1,0,14400,18));
 for(uint64_t t=1;t<=14400;t++)assert(tb_cal_observer_push(&observer,bar(t),t));
 assert(tb_cal_observer_packet(&observer,50,&base));
}
static tb_ratio_frame frame(double age,int normal){
 tb_ratio_frame r={0};r.mask=(UINT64_C(1)<<TB_R_AGE)|core;r.v[TB_R_AGE]=age;r.v[TB_R_ATR]=.01;
 if(normal){r.v[TB_R_MACD]=.8;r.v[TB_R_RSI]=.6;r.v[TB_R_ROC]=.02;r.v[TB_R_ADX]=.85;r.v[TB_R_REGIME]=1;r.v[TB_R_DI]=1;r.v[TB_R_VELOCITY]=.0005;r.v[TB_R_ACCEL]=0;r.v[TB_R_VOL_CHANGE]=1;}
 else{r.v[TB_R_MACD]=.02;r.v[TB_R_RSI]=0;r.v[TB_R_ROC]=.0002;r.v[TB_R_ADX]=.10;r.v[TB_R_REGIME]=.05;r.v[TB_R_DI]=-.05;r.v[TB_R_VELOCITY]=-.03;r.v[TB_R_ACCEL]=.02;r.v[TB_R_VOL_CHANGE]=8;}
 return r;
}
static void packet(tb_cal_packet *p,uint64_t origin,unsigned mode){
 *p=base;p->ratios.origin=origin;p->ratios.trailing.origin=origin;p->run_minutes=origin-p->dependency_start;p->closures=p->resets=p->reopened=p->closed_minutes=0;p->closure_jump_bps=0;
 for(unsigned f=0;f<TB_FRAMES;f++){
  p->count[f]=(origin-p->dependency_start)/steps[f];p->elapsed[f]=steps[f];
  unsigned normal=mode==1?0:mode==2?(f&1u):1;
  p->ratios.frame[f]=frame((double)(origin%steps[f])/(double)steps[f],(int)normal);
 }
 if(mode==3){p->ratios.frame[5].mask&=~(UINT64_C(1)<<TB_R_ADX);p->ratios.frame[5].v[TB_R_ADX]=0;}
 unsigned char wire[TB_CAL_RATIO_BYTES];assert(tb_cal_pack(p,wire,sizeof wire));
}
static void dump_input(const tb_cal_packet *p,uint64_t asof){
 printf("P %llu %llu %llu %llu %llu %llu %llu %llu %llu\n",(unsigned long long)p->ratios.origin,(unsigned long long)asof,(unsigned long long)p->calendar_id,(unsigned long long)p->dependency_start,(unsigned long long)p->run_minutes,(unsigned long long)p->closures,(unsigned long long)p->resets,(unsigned long long)p->reopened,(unsigned long long)p->closed_minutes);
 for(unsigned f=0;f<TB_FRAMES;f++){
  const tb_ratio_frame *r=&p->ratios.frame[f];
  printf("F %u %llu %.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g\n",f,(unsigned long long)r->mask,r->v[TB_R_AGE],r->v[TB_R_ATR],r->v[TB_R_MACD],r->v[TB_R_RSI],r->v[TB_R_ROC],r->v[TB_R_ADX],r->v[TB_R_REGIME],r->v[TB_R_DI],r->v[TB_R_VELOCITY],r->v[TB_R_ACCEL],r->v[TB_R_VOL_CHANGE]);
 }
}
static void dump_output(const tb_dse18_evidence *e){
 printf("O %u %u %u %u %u %u %u %u %u %u %u %u %llu %llu %llu",e->state,e->evidence_ready,e->essential_missing,e->stale,e->transient,e->persistent,e->recovery_confirmed,e->closure_break,e->missing_open_reset,e->unknown_reason,e->risk_streak,e->calm_streak,(unsigned long long)e->frame_valid_mask,(unsigned long long)e->frame_missing_mask,(unsigned long long)e->feature_mask);
 for(unsigned i=0;i<TB_DSE18_FEATURES;i++)printf(" %.17g",e->v[i]);
 putchar('\n');
}

static void closure_packet(tb_cal_packet *p,uint64_t origin,unsigned mode){
 packet(p,origin,mode);p->run_minutes=origin-19920u+1u;p->reopened=19920;p->closed_minutes=100;p->closures=1;
 p->count[0]=p->run_minutes;for(unsigned f=1;f<TB_FRAMES;f++)p->count[f]=50;
 unsigned char wire[TB_CAL_RATIO_BYTES];assert(tb_cal_pack(p,wire,sizeof wire));
}
static void after_closure(tb_cal_packet *p,const tb_cal_packet *prior,uint64_t origin,unsigned mode){
 *p=*prior;p->ratios.origin=origin;p->ratios.trailing.origin=origin;p->run_minutes=origin-p->reopened+1u;p->count[0]=p->run_minutes;
 for(unsigned f=0;f<TB_FRAMES;f++){unsigned normal=mode==0?1:0;p->ratios.frame[f]=frame((double)(origin%steps[f])/(double)steps[f],(int)normal);p->elapsed[f]=steps[f];}
 unsigned char wire[TB_CAL_RATIO_BYTES];assert(tb_cal_pack(p,wire,sizeof wire));
}
static void reset_packet(tb_cal_packet *p,const tb_cal_packet *prior,uint64_t origin,unsigned mode){
 packet(p,origin,mode);p->dependency_start=22800;p->run_minutes=origin-p->dependency_start;p->closures=prior->closures;p->resets=1;
 p->count[0]=p->run_minutes;for(unsigned f=1;f<TB_FRAMES;f++)p->count[f]=(origin-p->dependency_start)/steps[f];
 unsigned char wire[TB_CAL_RATIO_BYTES];assert(tb_cal_pack(p,wire,sizeof wire));
}
static void after_reset(tb_cal_packet *p,const tb_cal_packet *prior,uint64_t origin){
 *p=*prior;p->ratios.origin=origin;p->ratios.trailing.origin=origin;p->run_minutes=origin-p->dependency_start;p->count[0]=p->run_minutes;
 for(unsigned f=0;f<TB_FRAMES;f++){p->ratios.frame[f]=frame((double)(origin%steps[f])/(double)steps[f],1);p->elapsed[f]=steps[f];}
 unsigned char wire[TB_CAL_RATIO_BYTES];assert(tb_cal_pack(p,wire,sizeof wire));
}

int main(void){
 make_base();tb_dse18_tracker tracker;tb_dse18_evidence e;tb_dse18_tracker_init(&tracker);
 const unsigned modes[]={0,0,0,0,0,1,0,1,1,1,0,0,0,2,2,3,0,0,0};
 for(unsigned i=0;i<sizeof modes/sizeof *modes;i++){
  tb_cal_packet p;uint64_t origin=14401+i,asof=origin+(i==16?5u:0u);packet(&p,origin,modes[i]);dump_input(&p,asof);
  if(!tb_dse18_tracker_update(&tracker,&p,asof,&e))return 2;dump_output(&e);
 }
 tb_cal_packet closed,next;
 closure_packet(&closed,20160,0);dump_input(&closed,20160);if(!tb_dse18_tracker_update(&tracker,&closed,20160,&e))return 4;dump_output(&e);
 after_closure(&next,&closed,20161,0);dump_input(&next,20161);if(!tb_dse18_tracker_update(&tracker,&next,20161,&e))return 5;dump_output(&e);
 tb_cal_packet reset;reset_packet(&reset,&next,34800,0);dump_input(&reset,34800);if(!tb_dse18_tracker_update(&tracker,&reset,34800,&e))return 6;dump_output(&e);
 after_reset(&next,&reset,34801);dump_input(&next,34801);if(!tb_dse18_tracker_update(&tracker,&next,34801,&e))return 7;dump_output(&e);
 const double risk[]={.95,.90,.05,.10};const unsigned char valid[]={1,1,1,0};tb_dse18_panel panel;
 if(!tb_dse18_panel_evaluate(risk,valid,4,&panel))return 3;
 printf("Q %u %u %.17g %.17g %.17g %.17g %.17g %.17g\n",panel.available,panel.n,panel.mean,panel.maximum,panel.dispersion,panel.corroboration,panel.contradiction,panel.uncertainty);
 return 0;
}
