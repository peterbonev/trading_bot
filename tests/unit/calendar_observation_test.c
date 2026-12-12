#include "trading_bot/calendar_observation.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>
static tb_cal_observer o;static tb_observer legacy;static tb_cal_packet p,q;
static unsigned char bytes[TB_CAL_RATIO_BYTES],again[TB_CAL_RATIO_BYTES],old[TB_RATIO_WIRE_BYTES];
static tb_bar bar(uint64_t t){double c=100+.0001*(double)t;return (tb_bar){t,c-.001,c+.01,c-.01,c};}
static void feed(uint64_t a,uint64_t e){for(uint64_t t=a+1;t<=e;t++)assert(tb_cal_observer_push(&o,bar(t),t));}
int main(void){
 const uint64_t start=24000;tb_open_interval week[7];for(unsigned i=0;i<7;i++)week[i]=(tb_open_interval){start+10080*i,start+10080*i+7200};
 assert(tb_cal_observer_init(&o,week,7,start,week[6].end,17));feed(start,week[0].end);assert(!tb_cal_observer_packet(&o,50,&p));feed(week[1].start,week[1].end);
 assert(tb_cal_observer_packet(&o,50,&p)&&p.ratios.version==2&&p.count[5]==60&&p.dependency_start==start&&p.closed_minutes==2880&&p.reopened==week[1].start+1&&p.run_minutes==7200);
 double jump=10000*(log(bar(p.reopened).o)-log(bar(week[0].end).c));assert(fabs(jump-p.closure_jump_bps)<1e-12);
 for(unsigned i=2;i<7;i++)feed(week[i].start,week[i].end);
 assert(tb_cal_observer_packet(&o,50,&p)&&p.count[5]==210&&(p.ratios.frame[5].mask&(UINT64_C(1)<<(TB_R_MA+3))));
 assert(tb_cal_pack(&p,bytes,sizeof bytes)&&tb_cal_unpack(bytes,sizeof bytes,&q)&&tb_cal_pack(&q,again,sizeof again)&&!memcmp(bytes,again,sizeof bytes));
 tb_ratio_packet r;assert(!tb_ratio_pack(&p.ratios,old,sizeof old)&&!tb_ratio_unpack(bytes,sizeof old,&r)&&!tb_cal_unpack(bytes,sizeof bytes-1,&q));
 memcpy(again,bytes,sizeof bytes);memset(again+TB_RATIO_WIRE_BYTES,0,8);assert(!tb_cal_unpack(again,sizeof again,&q));memcpy(again,bytes,sizeof bytes);memset(again+TB_RATIO_WIRE_BYTES+56,0,8);again[TB_RATIO_WIRE_BYTES+62]=0xf8;again[TB_RATIO_WIRE_BYTES+63]=0x7f;assert(!tb_cal_unpack(again,sizeof again,&q));
 q=p;q.count[5]=49;assert(!tb_cal_pack(&q,again,sizeof again));q=p;q.closed_minutes=0;assert(!tb_cal_pack(&q,again,sizeof again));
 /* Observe first completed H4 after reopen, including actual elapsed wall time. */
 assert(tb_cal_observer_init(&o,week,7,start,week[6].end,17));feed(start,week[0].end);feed(week[1].start,week[1].end);feed(week[2].start,week[2].start+240);assert(!tb_cal_observer_packet(&o,50,&p));feed(week[2].start+240,week[2].start+241);assert(tb_cal_observer_packet(&o,50,&p)&&p.elapsed[5]==3120&&p.run_minutes==241);assert(!(p.ratios.frame[5].mask&(UINT64_C(1)<<TB_R_VELOCITY)));
 uint64_t t=week[2].start+243;assert(tb_cal_observer_push(&o,bar(t),t)&&o.calendar.resets==1&&o.dependency_start==t-1&&!o.reopened&&!o.closed_minutes&&!tb_cal_observer_packet(&o,50,&p));
 /* Exact legacy field parity on uninterrupted data, except version. */
 tb_open_interval open={start,start+14400};assert(tb_cal_observer_init(&o,&open,1,start,open.end,18));for(t=start+1;t<=open.end;t++){assert(tb_cal_observer_push(&o,bar(t),t));assert(tb_observer_push(&legacy,bar(t),t));}
 tb_observation tr;assert(tb_observer_features(&legacy,240,&tr)&&tb_ratio_encode(&legacy.indicators,&tr,50,&r));assert(tb_cal_observer_packet(&o,50,&p)&&!p.reopened&&!p.closures);assert(tb_ratio_pack(&r,old,sizeof old)&&tb_cal_pack(&p,bytes,sizeof bytes));assert(!memcmp(old+24,bytes+24,sizeof old-24));
 puts("calendar observation PASS: 210 H4, version isolation, closure jump, elapsed cadence, missing reset, exact uninterrupted payload parity");return 0;
}
