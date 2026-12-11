#include "observed_shadow.h"
int tb_observed_snapshot(const tb_observer *o,unsigned min,a4b_snapshot *out){
 if(!out)return 0;
 *out=(a4b_snapshot){0};if(!o||!min||!o->indicators.last)return 0;
 a4b_snapshot z={.at=o->indicators.last,.price=o->indicators.price};const unsigned map[5]={0,1,2,4,5};
 for(unsigned i=0;i<5;i++){tb_indicators x;if(!tb_indicator_snapshot(&o->indicators,map[i],&x)||x.count<50||x.consecutive<min||!x.pivot_valid)return 0;
  a4b_frame *f=z.f+i;*f=(a4b_frame){.at=x.at,.count=x.count,.complete=1,.pivot_valid=1,.regime=x.regime,.di=x.di,.close=x.close,.macd=x.macd,.roc=x.roc,.rsi=x.rsi,.adx=x.adx,.momentum=x.momentum[0],.atr=x.atr,.lower=x.lower,.upper=x.upper};
  for(unsigned j=0;j<7;j++){if(!isfinite(x.pivot[j]))return 0;f->levels[j]=x.pivot[j];}
  for(unsigned j=0;j<3;j++){f->r+=z.price>=x.pivot[j+1];f->s+=z.price<=x.pivot[j+4];}
 }
 *out=z;return 1;
}
int tb_shadow_evaluate_observed(const tb_observer *o,unsigned min,const tb_shadow_request *q,tb_shadow_result *out){
 if(!out)return A4N_REJECT;
 *out=(tb_shadow_result){0};if(!q||!q->journal||!a4j_admission_open(q->journal)||q->journal->s.losses>=3||(q->account&&q->account->halted))return A4N_FLATTEN;
 if(!o||!o->indicators.last||o->indicators.last%60||q->now_ms/60000!=o->indicators.last)return A4N_REJECT;
 tb_bar b[61];a4t_bar bars[61];a4b_snapshot s;if(!tb_observer_bars(o,60,b,61)||!tb_observed_snapshot(o,min,&s))return A4N_REJECT;
 for(unsigned i=0;i<61;i++)bars[i]=(a4t_bar){b[i].t,b[i].o,b[i].h,b[i].l,b[i].c};
 tb_shadow_request r=*q;r.bars=bars;r.bar_count=61;r.snapshot=&s;return tb_shadow_evaluate(&r,out);
}
