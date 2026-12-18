#include "trading_bot/observation.h"
#include <math.h>
int tb_observer_push(tb_observer *o,tb_bar b,uint64_t asof){
 if(!o)return 0;
 uint64_t prev=o->indicators.last;
 if(!tb_indicator_push(&o->indicators,b,asof))return 0;
 if(prev&&b.t-prev!=1)o->next=o->count=0;
 o->ring[o->next]=b;o->next=(o->next+1)%TB_OBS_CAP;if(o->count<TB_OBS_CAP)o->count++;return 1;
}
int tb_observer_bars(const tb_observer *o,unsigned w,tb_bar *out,size_t cap){
 if(!o||!out||(w!=60&&w!=240)||cap<w+1||o->count<w+1||o->count>TB_OBS_CAP||o->next>=TB_OBS_CAP)return 0;
 unsigned start=(o->next+TB_OBS_CAP-w-1)%TB_OBS_CAP;
 for(unsigned i=0;i<=w;i++){tb_bar b=o->ring[(start+i)%TB_OBS_CAP];if(!b.t||o->indicators.last<=w||b.t!=o->indicators.last-w+i)return 0;}
 for(unsigned i=0;i<=w;i++)out[i]=o->ring[(start+i)%TB_OBS_CAP];
 return 1;
}
int tb_observation_from_bars(const tb_bar *b,unsigned w,tb_observation *out){
 if(!out)return 0;
 *out=(tb_observation){0};if(!b||(w!=60&&w!=240)||b[w].t<=w)return 0;
 for(unsigned i=0;i<=w;i++)if(b[i].t!=b[w].t-w+i||!isfinite(b[i].o)||!isfinite(b[i].h)||!isfinite(b[i].l)||!isfinite(b[i].c)||b[i].l<=0||b[i].l>fmin(b[i].o,b[i].c)||b[i].h<fmax(b[i].o,b[i].c))return 0;
 tb_observation z={.origin=b[w].t,.version=2,.window=w};
 for(unsigned f=0;f<TB_FRAMES;f++){unsigned d=tb_frame_minutes[f];if(d>w)break;
  for(unsigned j=0;j<w/d;j++){unsigned a=1+j*d,e=a+d-1;double hi=b[a].h,lo=b[a].l,rv=0;
   for(unsigned k=a;k<=e;k++){hi=fmax(hi,b[k].h);lo=fmin(lo,b[k].l);double r=10000*(log(b[k].c)-log(b[k-1].c));rv+=r*r;}
   double op=log(b[a].o),c=log(b[e].c),h=log(hi),l=log(lo),v[6]={10000*(c-log(b[a-1].c)),10000*(c-op),10000*(h-l),10000*(h-fmax(op,c)),10000*(fmin(op,c)-l),rv/d};
   for(unsigned k=0;k<6;k++){if(!isfinite(v[k])||z.n>=TB_OBS_FEATURES)return 0;z.v[z.n++]=v[k];}
  }}
 if(z.n!=(w==60?474u:1902u))return 0;
 *out=z;return 1;
}
int tb_observer_features(const tb_observer *o,unsigned w,tb_observation *out){
 if(!out)return 0;
 *out=(tb_observation){0};tb_bar b[TB_OBS_CAP];if(!tb_observer_bars(o,w,b,TB_OBS_CAP))return 0;
 return tb_observation_from_bars(b,w,out);
}
int tb_observer_trend(const tb_observer *o,unsigned min,tb_trend_view *out){
 if(!out)return 0;
 *out=(tb_trend_view){0};if(!o||!o->indicators.last||!min)return 0;
 tb_trend_view z={.origin=o->indicators.last};
 /* Inspect completed higher frames first, then evaluate lower frames. */
 for(int f=TB_FRAMES-1;f>=0;f--){unsigned bit=1u<<f;tb_indicators *x=z.frame+f;if(!tb_indicator_snapshot(&o->indicators,(unsigned)f,x))continue;z.present|=bit;
  if(x->count<50||x->consecutive<min||!isfinite(x->macd)||!isfinite(x->roc)||!isfinite(x->rsi)||!isfinite(x->adx))continue;
  z.ready|=bit;if(x->adx<20)continue;
  if(x->regime==1&&x->di==1&&x->macd>0&&x->roc>0&&x->rsi>50)z.bull|=bit;
  if(x->regime==-1&&x->di==-1&&x->macd<0&&x->roc<0&&x->rsi<50)z.bear|=bit;
 }
 unsigned anchors=(1u<<4)|(1u<<5);if((z.bull&anchors)==anchors)z.anchor=1;else if((z.bear&anchors)==anchors)z.anchor=-1;
 unsigned agree=z.anchor==1?z.bull:z.anchor==-1?z.bear:0;
 for(unsigned f=0;f<TB_FRAMES;f++){unsigned bit=1u<<f;if(!(agree&bit))break;z.confirmed|=bit;z.depth++;}
 *out=z;return 1;
}
