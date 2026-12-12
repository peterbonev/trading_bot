#include "trading_bot/calendar_experts.h"
#include "nn_internal.h"
#include <math.h>
#include <string.h>
_Static_assert(TB_ME2_WEIGHTS==(TB_ME2_INPUT+1)*64+65*32+33*32+33*16+17*16+17*16,"V2 weights");
int tb_me2_prepare(const tb_cal_packet *p,const tb_me_normalizer *n,const uint64_t required[TB_FRAMES],double out[TB_ME2_INPUT]){
 if(!out)return 0;
 memset(out,0,TB_ME2_INPUT*sizeof *out);
 unsigned char wire[TB_CAL_RATIO_BYTES];
 if(!n||n->abi!=TB_ME2_ABI||n->n!=TB_ME2_NUMERIC||!n->mean||!n->scale||!tb_cal_pack(p,wire,sizeof wire))return 0;
 double x[TB_ME2_INPUT];if(!tb_me_values(&p->ratios,n,required,x))return 0;
 double v[TB_ME2_CALENDAR]={(double)(p->ratios.origin-p->dependency_start),(double)p->run_minutes,p->reopened?1:0,p->reopened?(double)(p->ratios.origin-p->reopened):0,(double)p->closed_minutes,p->closure_jump_bps};
 for(unsigned i=0;i<6;i++){v[6+i]=(double)p->count[i];v[12+i]=(double)p->elapsed[i];}
 for(unsigned i=0;i<TB_ME2_CALENDAR;i++){
  double m=n->mean[TB_ME_NUMERIC+i],s=n->scale[TB_ME_NUMERIC+i];
  if(!isfinite(m)||!isfinite(s)||s<=0||(i==2&&(m!=0||s!=1)))return 0;
  double z=(!p->reopened&&i>=3&&i<=5)?0:(v[i]-m)/s;
  if(!isfinite(z))return 0;
  x[TB_ME_INPUT+i]=z;
 }
 memcpy(out,x,sizeof x);return 1;
}
int tb_me2_infer(const tb_me_bank *b,const tb_cal_packet *p,tb_me_result *out){
 if(!out)return 0;
 memset(out,0,sizeof *out);if(!b)return 0;
 double x[TB_ME2_INPUT];if(!tb_me2_prepare(p,&b->normalizer,b->required,x))return 0;
 return tb_me_prepared(b,&p->ratios,x,TB_ME2_INPUT,TB_ME2_ABI,TB_ME2_WEIGHTS,out);
}
