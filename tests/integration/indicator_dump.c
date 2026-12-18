#include "trading_bot/indicators.h"
#include <stdio.h>
static tb_indicator_book b;
int main(void){unsigned long long t;double o,h,l,c;while(scanf("%llu %lf %lf %lf %lf",&t,&o,&h,&l,&c)==5){if(!tb_indicator_push(&b,(tb_bar){t,o,h,l,c},t))return 2;for(unsigned f=0;f<TB_FRAMES;f++){if(f==3||t%tb_frame_minutes[f])continue;tb_indicators z;if(!tb_indicator_snapshot(&b,f,&z))continue;printf("%llu %u %llu %d %d %u",t,f,(unsigned long long)z.count,z.regime,z.di,z.pivot_valid);double v[]={z.close,z.atr,z.rsi,z.macd,z.roc,z.adx,z.bb_mean,z.bb_sd,z.lower,z.upper,z.momentum[0],z.momentum[1],z.momentum[2]};for(unsigned i=0;i<sizeof(v)/sizeof(*v);i++)printf(" %.17g",v[i]);for(unsigned i=0;i<7;i++)printf(" %.17g",z.pivot[i]);puts("");}}return 0;}
