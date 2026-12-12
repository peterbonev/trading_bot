#include "trading_bot/calendar_experts.h"
#include <assert.h>
#include <math.h>
#include <string.h>
static tb_cal_packet p;static tb_me_bank b;static double mean[TB_ME2_NUMERIC],scale[TB_ME2_NUMERIC],w[8][TB_ME2_WEIGHTS],x[TB_ME2_INPUT];
int main(void){
 const unsigned steps[]={1,5,15,30,60,240};p.ratios.origin=p.ratios.trailing.origin=50400;p.ratios.version=2;p.ratios.trailing.version=2;p.ratios.trailing.window=240;p.ratios.trailing.n=1902;p.calendar_id=7;p.dependency_start=36000;p.run_minutes=14400;
 for(unsigned i=0;i<6;i++){p.ratios.frame[i].mask=3;p.ratios.frame[i].v[1]=.5;p.count[i]=14400/steps[i];p.elapsed[i]=steps[i];b.required[i]=3;}
 for(unsigned i=0;i<TB_ME2_NUMERIC;i++)scale[i]=1;
 mean[TB_ME_NUMERIC+3]=5;b.generation=3;b.normalizer=(tb_me_normalizer){mean,scale,TB_ME2_NUMERIC,50000,TB_ME2_ABI};
 for(unsigned i=0;i<8;i++)b.model[i]=(tb_me_model){w[i],TB_ME2_WEIGHTS,i,TB_ME2_ABI,3,50000};
 assert(tb_me2_prepare(&p,&b.normalizer,b.required,x)&&x[1]==.5&&x[TB_ME_NUMERIC+1]==1&&x[TB_ME_INPUT]==14400&&x[TB_ME_INPUT+3]==0&&x[TB_ME_INPUT+17]==240);
 tb_me_result z;assert(tb_me2_infer(&b,&p,&z)&&z.abi==2&&z.generation==3);assert(!tb_me_infer(&b,&p.ratios,&z));
 p.reopened=50160;p.run_minutes=241;p.closed_minutes=60;p.closure_jump_bps=-12;p.closures=1;p.count[0]=14340;
 assert(tb_me2_prepare(&p,&b.normalizer,b.required,x)&&x[TB_ME_INPUT+2]==1&&x[TB_ME_INPUT+3]==235&&x[TB_ME_INPUT+5]==-12);
 /* Connect reopening jump to momentum output through all six layers. */
 const unsigned widths[]={TB_ME2_INPUT,64,32,32,16,16,16};size_t off=0;
 for(unsigned l=0;l<6;l++){w[TB_ME_MOMENTUM][off+(l==0?TB_ME_INPUT+5:0)]=l==0?-1:1;off+=(widths[l]+1)*widths[l+1];}
 assert(off==TB_ME2_WEIGHTS&&tb_me2_infer(&b,&p,&z)&&z.expert[TB_ME_MOMENTUM].v[0]==12);
 b.model[0].abi=1;assert(!tb_me2_infer(&b,&p,&z));b.model[0].abi=2;
 p.calendar_id=0;assert(!tb_me2_prepare(&p,&b.normalizer,b.required,x));p.calendar_id=7;
 mean[TB_ME_NUMERIC+2]=1;assert(!tb_me2_prepare(&p,&b.normalizer,b.required,x));return 0;
}
