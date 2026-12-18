#include "trading_bot/calendar_experts.h"
#include <stdio.h>
#include <string.h>
static tb_cal_packet p;static double mean[TB_ME2_NUMERIC],scale[TB_ME2_NUMERIC],x[TB_ME2_INPUT];
static int emit(void){
 unsigned char wire[TB_CAL_RATIO_BYTES];uint64_t required[6]={3,3,3,3,3,3};
 tb_me_normalizer n={mean,scale,TB_ME2_NUMERIC,50000,TB_ME2_ABI};
 if(!tb_me2_prepare(&p,&n,required,x)||!tb_cal_pack(&p,wire,sizeof wire)||fwrite(wire,1,sizeof wire,stdout)!=sizeof wire)return 0;
 for(unsigned i=0;i<TB_ME2_INPUT;i++){uint64_t bits;unsigned char z[8];memcpy(&bits,x+i,8);for(unsigned j=0;j<8;j++)z[j]=(unsigned char)(bits>>(8*j));if(fwrite(z,1,8,stdout)!=8)return 0;}
 return 1;
}
int main(void){
 const unsigned steps[]={1,5,15,30,60,240};p.ratios.origin=p.ratios.trailing.origin=50401;p.ratios.version=2;p.ratios.trailing.version=2;p.ratios.trailing.window=240;p.ratios.trailing.n=1902;p.calendar_id=7;p.dependency_start=36000;p.run_minutes=14401;
 for(unsigned j=0;j<6;j++){
  tb_ratio_frame *f=&p.ratios.frame[j];f->mask=3|(UINT64_C(1)<<TB_R_RSI)|(UINT64_C(1)<<TB_R_REGIME)|(UINT64_C(1)<<TB_R_PATTERN);
  f->v[0]=(double)(50401%steps[j])/steps[j];f->v[1]=(j+1)*.125;f->v[TB_R_RSI]=-.25;f->v[TB_R_REGIME]=(int)(j%3)-1;f->v[TB_R_PATTERN]=j%2;
  p.count[j]=(50401/steps[j]*steps[j]-36000)/steps[j];p.elapsed[j]=steps[j];
 }
 for(unsigned i=0;i<TB_OBS_FEATURES;i++)p.ratios.trailing.v[i]=(i%7)*.125;
 for(unsigned i=0;i<TB_ME2_NUMERIC;i++){mean[i]=((int)(i%9)-4)*.125;scale[i]=(double)(1u<<(i%4));}
 mean[TB_ME_NUMERIC+2]=0;scale[TB_ME_NUMERIC+2]=1;
 if(!emit())return 1;
 p.reopened=50161;p.run_minutes=241;p.closed_minutes=60;p.closure_jump_bps=-12.25;p.closures=1;p.count[0]-=60;p.elapsed[5]=480;
 p.ratios.frame[5].mask&=~(UINT64_C(1)<<TB_R_RSI);p.ratios.frame[5].v[TB_R_RSI]=0;
 return !emit();
}
