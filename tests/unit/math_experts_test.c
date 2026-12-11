#include "trading_bot/math_experts.h"
#include <assert.h>
#include <float.h>
#include <math.h>
#include <stdio.h>
#include <string.h>
static tb_ratio_packet p;static tb_me_bank bank;static tb_me_result a,b;
static double mean[TB_ME_NUMERIC],scale[TB_ME_NUMERIC],w[TB_ME_EXPERTS][TB_ME_WEIGHTS],x[TB_ME_INPUT];
static void fixture(void){
 const unsigned step[]={1,5,15,30,60,240};p.origin=p.trailing.origin=50401;p.version=1;p.trailing.version=2;p.trailing.window=240;p.trailing.n=1902;
 bank.generation=3;bank.normalizer=(tb_me_normalizer){mean,scale,TB_ME_NUMERIC,50000,TB_ME_ABI};
 for(unsigned i=0;i<TB_ME_NUMERIC;i++)scale[i]=1;
 for(unsigned f=0;f<6;f++){p.frame[f].mask=3;p.frame[f].v[0]=(double)(p.origin%step[f])/step[f];p.frame[f].v[1]=.5;bank.required[f]=3;}
 p.frame[4].mask|=UINT64_C(1)<<TB_R_PIVOT|UINT64_C(1)<<(TB_R_PIVOT+1)|UINT64_C(1)<<(TB_R_PIVOT+4);
 for(unsigned e=0;e<TB_ME_EXPERTS;e++)bank.model[e]=(tb_me_model){w[e],TB_ME_WEIGHTS,e,TB_ME_ABI,3,50000};
}
static void connect(unsigned input){
 /* One synthetic causal route to output 0 in each of the eight banks. */
 const unsigned widths[]={TB_ME_INPUT,64,32,32,16,16,16};
 memset(w,0,sizeof w);
 for(unsigned e=0;e<TB_ME_EXPERTS;e++){size_t off=0;for(unsigned l=0;l<6;l++){w[e][off+(l==0?input:0)]=1;off+=(widths[l]+1)*widths[l+1];}assert(off==TB_ME_WEIGHTS);}
}
int main(void){
 fixture();mean[4]=123;assert(tb_me_prepare(&p,&bank.normalizer,bank.required,x)&&x[4]==0&&x[TB_ME_NUMERIC+4]==0&&x[1]==.5&&x[TB_ME_NUMERIC+1]==1);
 assert(tb_me_infer(&bank,&p,&a)&&a.generation==3&&a.origin==p.origin);
 for(unsigned h=0;h<4;h++){
  unsigned j=4*h;assert(fabs(a.expert[TB_ME_TREND].v[j]-1./3)<1e-14);assert(fabs(a.expert[TB_ME_VOLATILITY].v[j+3]-log(2))<1e-14);
  assert(a.expert[TB_ME_CANDLES].v[j]==.25&&a.expert[TB_ME_FIBONACCI].v[j]==.5&&a.expert[TB_ME_FIBONACCI].valid==0xffff);assert(a.expert[TB_ME_EXCURSION].v[j+2]==0);
 }
 /* Every expert demonstrably receives each of the six frames, the last
  * temporal feature and an explicit mask. Only synthetic wiring, not learning. */
 unsigned tested=0;
 for(unsigned f=0;f<6;f++){unsigned j=f*55+1;connect(j);assert(tb_me_infer(&bank,&p,&a));p.frame[f].v[1]=1;assert(tb_me_infer(&bank,&p,&b));for(unsigned e=0;e<8;e++)assert(b.expert[e].v[0]>a.expert[e].v[0]);p.frame[f].v[1]=.5;tested+=8;}
 connect(TB_ME_NUMERIC-1);assert(tb_me_infer(&bank,&p,&a));p.trailing.v[1901]=1;assert(tb_me_infer(&bank,&p,&b));for(unsigned e=0;e<8;e++)assert(b.expert[e].v[0]>a.expert[e].v[0]);tested+=8;
 connect(TB_ME_NUMERIC+4);assert(tb_me_infer(&bank,&p,&a));p.frame[0].mask|=UINT64_C(1)<<4;assert(tb_me_infer(&bank,&p,&b));for(unsigned e=0;e<8;e++)assert(b.expert[e].v[0]>a.expert[e].v[0]);tested+=8;
 p.frame[4].mask&=~(UINT64_C(1)<<TB_R_PIVOT);assert(tb_me_infer(&bank,&p,&a)&&a.expert[TB_ME_FIBONACCI].valid==0x6666&&a.expert[TB_ME_FIBONACCI].v[0]==0&&a.expert[TB_ME_FIBONACCI].v[3]==0);
 bank.model[7].generation++;assert(!tb_me_infer(&bank,&p,&a)&&a.generation==0);bank.model[7].generation--;
 bank.model[0].method=1;assert(!tb_me_infer(&bank,&p,&a));bank.model[0].method=0;
 bank.model[0].n--;assert(!tb_me_infer(&bank,&p,&a));bank.model[0].n++;
 bank.normalizer.fit_end=p.origin;assert(!tb_me_infer(&bank,&p,&a));bank.normalizer.fit_end=50000;
 scale[4]=0;assert(!tb_me_infer(&bank,&p,&a));scale[4]=1;
 p.frame[0].mask|=UINT64_C(1)<<TB_R_REGIME;p.frame[0].v[TB_R_REGIME]=.5;assert(!tb_me_infer(&bank,&p,&a));p.frame[0].v[TB_R_REGIME]=0;
 p.frame[0].mask&=~UINT64_C(2);p.frame[0].v[1]=0;assert(!tb_me_infer(&bank,&p,&a));p.frame[0].mask|=2;p.frame[0].v[1]=.5;
 w[7][0]=NAN;assert(!tb_me_infer(&bank,&p,&a)&&a.origin==0&&a.expert[0].valid==0);w[7][0]=0;
 w[0][1]=DBL_MAX;p.frame[0].v[1]=2;assert(!tb_me_infer(&bank,&p,&a));p.frame[0].v[1]=.5;
 printf("math experts PASS: %u cross-frame/temporal/mask paths; %u weights/expert; %u outputs; all-bank failure, cutoff, masks and domains\n",tested,TB_ME_WEIGHTS,TB_ME_OUTPUT*TB_ME_EXPERTS);return 0;
}
