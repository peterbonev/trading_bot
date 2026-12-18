#include "trading_bot/observation.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>
static tb_observer o;
static tb_bar bar(uint64_t t){double c=100+.001*t+.05*sin(t*.17);return (tb_bar){t,c-.01,c+.02,c-.02,c};}
int main(void){
 tb_observation x,y,z;tb_trend_view v;tb_bar b[241];
 assert(!tb_observer_features(&o,60,&x));assert(!tb_observer_trend(&o,20,&v));
 for(uint64_t t=1;t<=240;t++)assert(tb_observer_push(&o,bar(t),t));
 assert(!tb_observer_features(&o,240,&x));assert(tb_observer_features(&o,60,&x)&&x.n==474&&x.origin==240&&x.version==2);
 assert(tb_observer_push(&o,bar(241),241));assert(tb_observer_features(&o,240,&x)&&x.n==1902&&x.origin==241&&x.window==240);
 assert(tb_observer_bars(&o,240,b,241)&&b[0].t==1&&b[240].t==241);double sum=0;for(unsigned i=1;i<=240;i++)sum+=x.v[6*(i-1)];assert(fabs(sum-x.v[1896])<1e-10);
 assert(tb_observation_from_bars(b,240,&z)&&z.n==1902&&z.origin==241&&!memcmp(x.v,z.v,sizeof z.v));
 assert(!tb_observation_from_bars(NULL,240,&z)&&!tb_observation_from_bars(b,239,&z)&&!tb_observation_from_bars(b,60,NULL));
 tb_bar saved=b[17];b[17].t++;assert(!tb_observation_from_bars(b,240,&z)&&z.n==0);b[17]=saved;
 b[17].h=INFINITY;assert(!tb_observation_from_bars(b,240,&z)&&z.n==0);b[17]=saved;
 b[17].l=0;assert(!tb_observation_from_bars(b,240,&z)&&z.n==0);b[17]=saved;
 b[17].o=b[17].h+1;assert(!tb_observation_from_bars(b,240,&z)&&z.n==0);b[17]=saved;
 assert(!tb_observer_push(&o,bar(241),241));assert(!tb_observer_push(&o,bar(242),241));assert(tb_observer_features(&o,240,&y)&&!memcmp(x.v,y.v,sizeof x.v));
 for(uint64_t t=242;t<=14400;t++)assert(tb_observer_push(&o,bar(t),t));
 assert(tb_observer_bars(&o,240,b,241)&&b[0].t==14160&&b[240].t==14400);assert(tb_observer_trend(&o,20,&v)&&v.present==63&&v.ready==63);assert(v.frame[5].at==14400&&v.frame[5].count==60);
 assert(tb_observer_push(&o,bar(14401),14401));assert(tb_observer_trend(&o,20,&v)&&v.frame[5].at==14400);assert(tb_observer_features(&o,60,&x)&&x.origin==14401);
 /* Controlled indicator states for testing ordered validation masks only. */
 for(unsigned f=0;f<6;f++){tb_indicators *s=&o.indicators.frame[f].last;s->regime=s->di=1;s->macd=s->roc=1;s->rsi=60;s->adx=25;}
 assert(tb_observer_trend(&o,20,&v)&&v.anchor==1&&v.depth==6&&v.confirmed==63);
 o.indicators.frame[2].last.di=-1;assert(tb_observer_trend(&o,20,&v)&&v.anchor==1&&v.depth==2&&v.confirmed==3);
 o.indicators.frame[5].last.di=-1;assert(tb_observer_trend(&o,20,&v)&&v.anchor==0&&v.depth==0);
 assert(tb_observer_push(&o,bar(14403),14403));assert(!tb_observer_features(&o,60,&x)&&x.n==0);assert(tb_observer_trend(&o,20,&v)&&v.present==1&&v.ready==0);
 for(uint64_t t=14404;t<=14463;t++)assert(tb_observer_push(&o,bar(t),t));
 assert(tb_observer_features(&o,60,&x)&&x.origin==14463);assert(!tb_observer_features(&o,240,&y));assert(!tb_observer_bars(&o,60,b,60));
 puts("A167 PASS: rolling windows, direct-bar malformed rejection, ring wrap, causality, H4 anchors, bottom-up agreement and gap recovery");return 0;
}
