/* Offline research tool: the native M02.9 ATR and EWMA volatility at each
 * stride-aligned origin, over up to 512 consecutive M1 bars. No order
 * authority. Input as corpus18_extract (calendar fields are read and ignored). */
#include "trading_bot/volatility_normalization.h"
#include <stdio.h>
#include <string.h>
#include <inttypes.h>

typedef struct {uint64_t origin;double atr_relative,ewma;} record;
_Static_assert(sizeof(record)==24,"record layout");

int main(void){
 uint64_t id,stride,a,z;size_t n,used=0;
 if(scanf("%"SCNu64" %"SCNu64" %zu",&id,&stride,&n)!=3||!stride)return 2;
 for(size_t i=0;i<n;i++)if(scanf("%"SCNu64" %"SCNu64,&a,&z)!=2)return 2;
 static tb_bar bars[TB_VOL_NORM_MAX_OBS];tb_bar b;int got;
 while((got=scanf("%"SCNu64" %lf %lf %lf %lf",&b.t,&b.o,&b.h,&b.l,&b.c))==5){
  if(used&&b.t!=bars[used-1].t+1)used=0;
  if(used==TB_VOL_NORM_MAX_OBS){memmove(bars,bars+1,(used-1)*sizeof *bars);used--;}
  bars[used++]=b;
  if(b.t%stride||used<31)continue;
  tb_vol_norm_request q={.bars=bars,.n=used,.asof=b.t,.step=1,.max_staleness=1,.valid_until=b.t+60,
   .policy={.atr_period=14,.min_ewma_returns=30,.ewma_decay=0.94,.critical_z=1.0,.regime_cut_low=0.8,.regime_cut_high=1.2}};
  tb_volatility_context c;
  if(!tb_volatility_context_evaluate(&q,&c)){fprintf(stderr,"volatility rejected %"PRIu64"\n",b.t);return 4;}
  if(!c.available)continue;
  record r={b.t,c.atr_relative,c.ewma_volatility};
  if(fwrite(&r,sizeof r,1,stdout)!=1)return 6;
 }
 return got==EOF?0:2;
}
