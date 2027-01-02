#define _POSIX_C_SOURCE 200809L
#include "paper.h"
#include <assert.h>
#include <fcntl.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

static tbp_calendar cal;
static tbp_model model;

static void sessions(void){
 tb_open_interval s[8];
 /* winter: Sunday 2027-01-03 22:00 to Friday 2027-01-08 22:00 UTC */
 uint64_t monday=(uint64_t)tbp_days_from_civil(2027,1,4)*1440;
 assert(tbp_fx_sessions(monday,monday+60,s,8)==1);
 assert(s[0].start==monday-120&&s[0].end==monday+4*1440+22*60);
 /* summer time moves both edges an hour earlier */
 monday=(uint64_t)tbp_days_from_civil(2027,7,5)*1440;
 assert(tbp_fx_sessions(monday,monday+60,s,8)==1&&s[0].start==monday-180);
}
static void calendar(void){
 const char *json="[{\"title\":\"CPI y\\/y\",\"country\":\"USD\",\"date\":\"2027-01-13T08:30:00-05:00\",\"impact\":\"High\",\"forecast\":\"2%\"},"
  "{\"title\":\"Sales }\",\"country\":\"EUR\",\"date\":\"2027-01-13T10:00:00+01:00\",\"impact\":\"Low\"},"
  "{\"title\":\"GDP\",\"country\":\"JPY\",\"date\":\"2027-01-13T10:00:00+01:00\",\"impact\":\"High\"}]";
 int64_t now=tbp_days_from_civil(2027,1,11)*1440;
 assert(tbp_calendar_load_json(&cal,json,now)==3&&cal.n==1);
 assert(tbp_calendar_load_json(&cal,json,now+30*1440)==0&&tbp_calendar_load_json(&cal,"[]",now)==0); /* stale or empty */
 assert(tbp_calendar_load_json(&cal,"[{\"title\":\"CPI\",\"country\":\"USD\",\"impact\":\"High\",\"date\":\"2027-01-13T13:30:00Z\"}]",now)==-1);
 int64_t at=tbp_days_from_civil(2027,1,13)*1440+13*60+30;
 assert(cal.e[0].minute==at&&!strcmp(cal.e[0].title,"CPI y/y"));
 assert(tbp_calendar_load_json(&cal,json,now)==3&&cal.n==1); /* no duplicates */
 assert(tbp_calendar_load_json(&cal,"<html>busy</html>",now)==-1);
 assert(tbp_calendar_load_json(&cal,"[{\"title\":\"cut",now)==-1);
 double x[TBP_NEWS];
 tbp_calendar_news(&cal,at-59,x);assert(x[0]==1&&x[1]==0&&x[2]==1&&x[3]==1&&fabs(x[4]-log1p(59))<1e-12);
 tbp_calendar_news(&cal,at-60,x);assert(x[3]==0);
 assert(tbp_calendar_blackout(&cal,at-30,30,5)&&tbp_calendar_blackout(&cal,at+5,30,5));
 assert(!tbp_calendar_blackout(&cal,at-31,30,5)&&!tbp_calendar_blackout(&cal,at+6,30,5));
}
static void feed(void){
 tb_bar b[4];
 const char *k="[[60000,\"1.1\",\"1.2\",\"1.0\",\"1.15\",\"5\",119999,\"x\"],[120000,\"1.15\",\"1.16\",\"1.14\",\"1.15\",\"5\",179999,\"x\"]]";
 assert(tbp_parse_klines(k,150000,b,4)==1&&b[0].t==2&&b[0].c==1.15); /* the open candle is left out */
 assert(tbp_parse_klines("[]",150000,b,4)==0&&tbp_parse_klines("{\"code\":-1}",150000,b,4)==-1);
 double bid,ask;
 assert(tbp_parse_quote("{\"symbol\":\"EURUSDT\",\"bidPrice\":\"1.1000\",\"bidQty\":\"1\",\"askPrice\":\"1.1001\"}",&bid,&ask)&&bid<ask);
 assert(!tbp_parse_quote("{\"bidPrice\":\"1.2\",\"askPrice\":\"1.1\"}",&bid,&ask));
}
static void engine(void){
 char path[]="/tmp/tbp_test_XXXXXX";int fd=mkstemp(path);assert(fd>=0);close(fd);
 tbp_config c=tbp_default_config();c.max_trades_day=2;c.max_daily_loss_bps=20;
 static tbp_calendar none;
 tbp_engine e;assert(tbp_engine_open(&e,path));
 uint64_t t=100*1440;
 tbp_signal s={.origin=t,.side=1,.fifth=2,.close=1};
 assert(!tbp_entry_block(&e,&c,&none,&s,t,1.0,1.0001));
 assert(tbp_entry_block(&e,&c,&none,&s,t,1.0,1.001)); /* spread */
 assert(tbp_entry_block(&e,&c,&cal,&s,(uint64_t)cal.e[0].minute,1.0,1.0001));
 s.fifth=0;assert(tbp_entry_block(&e,&c,&none,&s,t,1.0,1.0001));s.fifth=2;
 assert(tbp_enter(&e,&c,&s,t,1.0,1.0001)&&e.entry==1.0001);
 assert(tbp_entry_block(&e,&c,&none,&s,t,1.0,1.0001)&&!tbp_enter(&e,&c,&s,t,1.0,1.0001));
 assert(!tbp_on_quote(&e,&c,t+1,1.0001,1.0002,0));
 tbp_engine_close(&e);
 assert(tbp_engine_open(&e,path)&&e.open&&e.side==1&&e.trades_today==1); /* restart */
 assert(tbp_on_quote(&e,&c,t+2,0.9970,0.9971,0)&&!e.open); /* stop fills at the bid, through the level */
 assert(e.pnl_today<-30);
 assert(!strcmp(tbp_entry_block(&e,&c,&none,&s,t+3,1.0,1.0001),"daily loss limit"));
 assert(!tbp_entry_block(&e,&c,&none,&s,t+1440,1.0,1.0001)); /* new day */
 s.side=-1;s.high=1;assert(tbp_enter(&e,&c,&s,t+1440,1.0,1.0001));
 assert(tbp_on_quote(&e,&c,t+1441,0.9960,0.9961,0)&&fabs(e.pnl_today-(30-c.fee_bps))<1e-6); /* target */
 s.side=1;assert(tbp_enter(&e,&c,&s,t+1442,1.0,1.0001));
 assert(tbp_on_bar(&e,&c,(tb_bar){t+1443,1.0,1.01,0.99,1.0},0)); /* both touched: stop first */
 assert(e.pnl_total<e.pnl_today+0.001&&e.closed==3);
 assert(!strcmp(tbp_entry_block(&e,&c,&none,&s,t+1500,1.0,1.0001),"daily trade limit"));
 assert(tbp_enter(&e,&c,&s,t+2880,1.0,1.0001)&&tbp_on_quote(&e,&c,t+2880+240,1.0,1.0001,0)); /* time */
 assert(tbp_enter(&e,&c,&s,t+4320,1.0,1.0001)&&tbp_on_quote(&e,&c,t+4321,1.0,1.0001,1));  /* kill */
 tbp_engine_close(&e);
 FILE *f=fopen(path,"a");fputs("{\"event\":\"op",f);fclose(f);
 assert(!tbp_engine_open(&e,path)); /* a damaged journal is refused */
 unlink(path);
}
static void failures(void){
 char path[]="/tmp/tbp_fail_XXXXXX";int fd=mkstemp(path);assert(fd>=0);close(fd);
 tbp_config c=tbp_default_config();tbp_engine e;assert(tbp_engine_open(&e,path));
 tbp_signal s={.side=1,.fifth=2};
 assert(tbp_enter(&e,&c,&s,1000,1.0,1.0001));
 close(e.fd);e.fd=open("/dev/full",O_WRONLY); /* the disk fills up */
 for(int i=0;i<50;i++)assert(!tbp_on_quote(&e,&c,1001,0.99,0.9901,0));
 assert(e.failed&&e.open);tbp_engine_close(&e);
 assert(tbp_engine_open(&e,path)&&e.open&&!e.failed); /* journal still readable */
 assert(tbp_flatten(&e,&c,1002,1.0,"weekend")&&!e.open);tbp_engine_close(&e);unlink(path);
}
static void gaps(void){
 static tbp_state a;uint64_t t=(uint64_t)tbp_days_from_civil(2027,1,4)*1440;
 assert(tbp_state_init(&a,t-10,t+5000));a.max_fill=10;
 tbp_signal x;tb_bar b={t+1,1,1,1,1};
 assert(tbp_state_push(&a,&model,&cal,b,&x)==0);
 b.t=t+5;assert(tbp_state_push(&a,&model,&cal,b,&x)==0&&a.filled==3&&a.total==5);
 b.t=t+100;assert(tbp_state_push(&a,&model,&cal,b,&x)==0&&a.filled==3); /* too long to fill */
 tbp_state_free(&a);
}
static void config(void){
 char path[]="/tmp/tbp_conf_XXXXXX";int fd=mkstemp(path);assert(fd>=0);close(fd);
 tbp_config c=tbp_default_config();
 FILE *f=fopen(path,"w");fputs("# note\ntarget_mid_bps=12\nmax_trades_per_day=0\nnotify_url=https://example.org/x\n",f);fclose(f);
 assert(tbp_config_load(&c,path)&&c.target_mid==12&&c.max_trades_day==0);
 f=fopen(path,"w");fputs("max_spred_bps=1\n",f);fclose(f);assert(!tbp_config_load(&c,path));
 f=fopen(path,"w");fputs("fee_bps=-1\n",f);fclose(f);assert(!tbp_config_load(&c,path));
 unlink(path);
}
int main(int argc,char **argv){
 assert(argc==2&&tbp_model_load(&model,argv[1]));
 assert(!tbp_model_load(&model,"/dev/null"));
 sessions();calendar();feed();engine();config();failures();gaps();
 puts("paper_test: ok");return 0;
}
