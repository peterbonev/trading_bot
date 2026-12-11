#include "observed_shadow.h"
#include <assert.h>
#include <stdio.h>
static tb_observer o;
int main(void){
 for(uint64_t t=1;t<=14400;t++){double c=100+.001*t+.05*sin(t*.17);assert(tb_observer_push(&o,(tb_bar){t,c-.01,c+.02,c-.02,c},t));}
 a4b_snapshot s;assert(tb_observed_snapshot(&o,20,&s)&&s.at==14400&&s.f[4].at==14400&&s.f[4].count==60);
 const unsigned map[5]={0,1,2,4,5};for(unsigned f=0;f<5;f++){tb_indicators i;assert(tb_indicator_snapshot(&o.indicators,map[f],&i));assert(s.f[f].macd==i.macd&&s.f[f].lower==i.lower&&s.f[f].levels[0]==i.pivot[0]);}
 tb_bar b[61];a4t_bar a[61];assert(tb_observer_bars(&o,60,b,61));for(unsigned i=0;i<61;i++)a[i]=(a4t_bar){b[i].t,b[i].o,b[i].h,b[i].l,b[i].c};a4t_tensor t;assert(a4t_build(a,&t));double raw[474];assert(a4g_flat(&t,raw));tb_observation v;assert(tb_observer_features(&o,60,&v));for(unsigned i=0;i<474;i++)assert(raw[i]==v.v[i]);
 a4j j={.fd=1};tb_shadow_request r={.journal=&j,.now_ms=14400*60000ULL};tb_shadow_result out;assert(tb_shadow_evaluate_observed(&o,20,&r,&out)==A4N_REJECT&&out.order.qty==0);j.s.halted=1;assert(tb_shadow_evaluate_observed(&o,20,&r,&out)==A4N_FLATTEN);j.s.halted=0;
 assert(tb_observer_push(&o,(tb_bar){14401,115,116,114,115},14401));r.now_ms=14401*60000ULL;assert(tb_shadow_evaluate_observed(&o,20,&r,&out)==A4N_REJECT);assert(tb_observer_push(&o,(tb_bar){14403,115,116,114,115},14403));assert(!tb_observed_snapshot(&o,20,&s));
 puts("A167 PASS: native snapshot mapping, exact V1 feature parity and observed shadow guards");return 0;
}
