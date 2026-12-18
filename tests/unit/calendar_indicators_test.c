#include "trading_bot/calendar_indicators.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>
static tb_calendar_book b;
static tb_indicator_book legacy;
static tb_bar bar(uint64_t t){double p=100+(double)(t%1000000)*.0001;return (tb_bar){t,p,p+.01,p-.01,p+.001};}
static void feed(uint64_t a,uint64_t e){for(uint64_t t=a+1;t<=e;t++)assert(tb_calendar_push(&b,bar(t),t));}
int main(void){
 const uint64_t start=24000;tb_open_interval week[7];
 for(unsigned i=0;i<7;i++)week[i]=(tb_open_interval){start+10080*i,start+10080*i+7200};
 assert(tb_calendar_init(&b,week,7,start,week[6].end,1));
 feed(week[0].start,week[0].end);assert(b.book.frame[5].last.count==30&&!tb_calendar_ready(&b,50));
 assert(!tb_calendar_push(&b,bar(week[0].end+1),week[0].end+1));assert(b.book.last==week[0].end);
 uint64_t t=week[1].start+1;assert(tb_calendar_push(&b,bar(t),t)&&b.transition==TB_CAL_CLOSURE&&b.closures==1&&b.book.frame[5].last.count==30&&b.run_minutes==1);
 tb_indicators z;assert(!tb_calendar_snapshot(&b,5,&z));assert(!tb_calendar_ready(&b,50));
 feed(t,week[1].end);assert(tb_calendar_ready(&b,50)&&b.book.frame[5].last.consecutive==60);
 for(unsigned i=2;i<7;i++)feed(week[i].start,week[i].end);
 assert(b.book.frame[5].last.count==210&&b.book.frame[5].last.consecutive==210&&b.closures==6&&b.resets==0);
 assert(tb_calendar_snapshot(&b,5,&z)&&z.ma_mask==15&&isfinite(z.ma[3]));double mean=0;for(unsigned i=0;i<200;i++)mean+=b.book.frame[5].bars[i].c;assert(fabs(z.ma[3]-mean/200)<1e-12);
 /* Daily interruptions inside UTC H4 buckets: incomplete buckets discarded. */
 tb_open_interval daily[40];for(unsigned i=0;i<40;i++)daily[i]=(tb_open_interval){start+1440*i+60,start+1440*(i+1)};
 assert(tb_calendar_init(&b,daily,40,start,daily[39].end,2));
 for(unsigned i=0;i<40;i++)feed(daily[i].start,daily[i].end);
 assert(b.book.frame[5].last.count==200&&b.book.frame[5].last.consecutive==200&&b.book.frame[5].last.ma_mask==15&&tb_calendar_ready(&b,50));assert(b.closures==39&&b.resets==0);
 /* A closure inside the same H4 bucket cannot join its two partial pieces. */
 tb_open_interval split[]={{start,start+300},{start+360,start+720}};
 assert(tb_calendar_init(&b,split,2,start,start+720,6));feed(start,start+300);feed(start+360,start+720);
 assert(b.book.frame[5].last.count==2&&b.book.frame[5].bars[0].t==start+240&&b.book.frame[5].bars[1].t==start+720&&b.closures==1);
 /* Missing open bar even across a scheduled closure resets full recursive state. */
 assert(tb_calendar_init(&b,week,7,start,week[6].end,3));feed(start,week[0].end-1);
 t=week[1].start+1;assert(tb_calendar_push(&b,bar(t),t)&&b.transition==TB_CAL_MISSING&&b.resets==1&&b.closures==0&&b.book.frame[5].last.count==0&&b.book.frame[0].last.count==1&&!tb_calendar_ready(&b,50));
 assert(tb_calendar_push(&b,bar(t+2),t+2)&&b.transition==TB_CAL_MISSING&&b.resets==2&&b.book.frame[0].last.count==1);
 tb_bar bad=bar(t+3);bad.h=NAN;assert(!tb_calendar_push(&b,bad,t+3)&&b.book.last==t+2&&b.resets==2);assert(!tb_calendar_push(&b,bar(t+3),t+2));
 /* Adjacent intervals are not closures, contiguous behavior matches legacy. */
 tb_open_interval adjacent[]={{start,start+7200},{start+7200,start+14400}};
 assert(tb_calendar_init(&b,adjacent,2,start,start+14400,4));
 for(t=start+1;t<=start+14400;t++){assert(tb_calendar_push(&b,bar(t),t));assert(tb_indicator_push(&legacy,bar(t),t));}
 assert(!b.closures&&!b.resets&&tb_calendar_ready(&b,50));
 for(unsigned f=0;f<6;f++){tb_indicators a,c;assert(tb_calendar_snapshot(&b,f,&a)&&tb_indicator_snapshot(&legacy,f,&c));assert(a.count==c.count&&a.consecutive==c.consecutive&&a.ma_mask==c.ma_mask&&a.macd==c.macd&&a.atr==c.atr&&a.bb_mean==c.bb_mean&&a.patterns==c.patterns);}
 tb_open_interval overlap[]={{start,start+10},{start+9,start+20}};assert(!tb_calendar_init(&b,overlap,2,start,start+20,5)&&b.calendar_id==4);
 assert(!tb_calendar_push(&b,bar(start+14401),start+14401));
 /* Malformed calendar definitions and stale/nonfinite bars fail without mutation. */
 const uint64_t saved_last=b.book.last;const unsigned saved_id=b.calendar_id;
 tb_open_interval zero[]={{start,start}};
 tb_open_interval before[]={{start-1,start+10}};
 tb_open_interval beyond[]={{start,start+14401}};
 assert(!tb_calendar_init(NULL,adjacent,2,start,start+14400,5));
 assert(!tb_calendar_init(&b,NULL,2,start,start+14400,5));
 assert(!tb_calendar_init(&b,adjacent,0,start,start+14400,5));
 assert(!tb_calendar_init(&b,adjacent,2,start,start+14400,0));
 assert(!tb_calendar_init(&b,adjacent,2,start,start,5));
 assert(!tb_calendar_init(&b,adjacent,2,start,UINT64_MAX-239,5));
 assert(!tb_calendar_init(&b,zero,1,start,start+14400,5));
 assert(!tb_calendar_init(&b,before,1,start,start+14400,5));
 assert(!tb_calendar_init(&b,beyond,1,start,start+14400,5));
 assert(b.calendar_id==saved_id&&b.book.last==saved_last);
 tb_calendar_book fresh={0};tb_open_interval single[]={{start,start+7200}};
 assert(tb_calendar_init(&fresh,single,1,start,start+7200,7));
 assert(!tb_calendar_push(NULL,bar(start+1),start+1));
 assert(!tb_calendar_push(&fresh,bar(start),start));
 assert(!tb_calendar_push(&fresh,bar(start+1),start));
 tb_bar nonfinite=bar(start+1);nonfinite.h=NAN;
 assert(!tb_calendar_push(&fresh,nonfinite,start+1)&&fresh.book.last==0);
 assert(tb_calendar_push(&fresh,bar(start+1),start+1));
 assert(fresh.transition==TB_CAL_FIRST&&fresh.run_minutes==1&&fresh.book.frame[0].last.count==1);
 assert(!tb_calendar_push(&fresh,bar(start+1),start+1)&&fresh.book.frame[0].last.count==1);
 assert(!tb_calendar_push(&fresh,bar(start+7201),start+7201)&&fresh.book.frame[0].last.count==1);
 assert(!tb_calendar_ready(NULL,50)&&!tb_calendar_ready(&fresh,49));
 assert(!tb_calendar_snapshot(NULL,0,&z)&&!tb_calendar_snapshot(&fresh,TB_FRAMES,&z));
 puts("calendar indicators PASS: 210 weekly H4, 200 daily H4, MA200, missing-open reset, stale snapshot, contiguous legacy parity");return 0;
}
