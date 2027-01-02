/* Paper trading bot: public market data in, simulated orders out. It reads
 * Binance's public EUR/USDT candles and best bid/ask and a public release
 * calendar through curl, and writes only its own files. It has no order
 * authority: there is no order endpoint, key or account anywhere in it.
 *
 *   paper_bot --model FILE --data DIR [--config FILE] [--news CSV]     live
 *   paper_bot --model FILE --replay BARS.csv --news CSV [--data DIR]
 *             [--signals OUT.csv]                                      replay
 *
 * BARS.csv: close-time minute,open,high,low,close. Stop with SIGINT/SIGTERM.
 * A file named KILL in DIR closes the position and blocks new ones. */
#define _POSIX_C_SOURCE 200809L
#define _DEFAULT_SOURCE
#include "paper.h"
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <math.h>
#include <signal.h>
#include <spawn.h>
#include <stdarg.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define WARMUP_DAYS 60
#define CALENDAR_MAX_AGE (24*3600)
#define BODY_MAX (1u<<21)
#define KLINES "https://data-api.binance.vision/api/v3/klines?symbol=EURUSDT&interval=1m&limit=1000&startTime=%"PRIu64
#define QUOTE "https://data-api.binance.vision/api/v3/ticker/bookTicker?symbol=EURUSDT"
#define CALENDAR "https://nfs.faireconomy.media/ff_calendar_thisweek.json"

extern char **environ;
static volatile sig_atomic_t stopping;
static void stop(int s){(void)s;stopping=1;}
static tbp_model model;
static tbp_calendar calendar;
static char notify_url[300];

static void say(const char *format,...){
 char text[400],stamp[24];time_t now=time(NULL);struct tm t;gmtime_r(&now,&t);
 strftime(stamp,sizeof stamp,"%Y-%m-%dT%H:%M:%SZ",&t);
 va_list a;va_start(a,format);vsnprintf(text,sizeof text,format,a);va_end(a);
 printf("%s %s\n",stamp,text);fflush(stdout);
}
/* Runs curl without a shell. Returns the body (caller frees) or NULL. */
static char *run_curl(char *const argv[]){
 int fd[2];if(pipe(fd))return NULL;
 posix_spawn_file_actions_t act;posix_spawn_file_actions_init(&act);
 posix_spawn_file_actions_adddup2(&act,fd[1],1);posix_spawn_file_actions_addclose(&act,fd[0]);posix_spawn_file_actions_addclose(&act,fd[1]);
 pid_t pid;int failed=posix_spawnp(&pid,"curl",&act,NULL,argv,environ);
 posix_spawn_file_actions_destroy(&act);close(fd[1]);
 if(failed){close(fd[0]);return NULL;}
 char *body=malloc(BODY_MAX);size_t n=0;ssize_t got=0;
 while(body&&n<BODY_MAX-1){got=read(fd[0],body+n,BODY_MAX-1-n);if(got<0&&errno==EINTR)continue;if(got<=0)break;n+=(size_t)got;}
 close(fd[0]);
 int status=0;while(waitpid(pid,&status,0)<0&&errno==EINTR){}
 if(!body||got<0||n>=BODY_MAX-1||!WIFEXITED(status)||WEXITSTATUS(status)){free(body);return NULL;}
 body[n]=0;return body;
}
static char *get(const char *url){
 char *argv[]={"curl","-sS","--fail","--proto","=https","--max-time","20","--",(char *)url,NULL};
 return run_curl(argv);
}
static void notify(const char *text){
 say("%s",text);
 if(!notify_url[0])return;
 char *argv[]={"curl","-sS","--fail","--proto","=https","--max-time","10","--data-raw",(char *)text,"--",notify_url,NULL};
 free(run_curl(argv));
}
static void load_notify(const char *path){
 FILE *f=fopen(path,"r");if(!f)return;
 char line[400];
 while(fgets(line,sizeof line,f))if(!strncmp(line,"notify_url=https://",19)){
  line[strcspn(line,"\r\n")]=0;if(strlen(line+11)<sizeof notify_url)memcpy(notify_url,line+11,strlen(line+11)+1);
 }
 fclose(f);
}

static int replay(const char *bars_path,const char *signals_path,const tbp_config *c,tbp_engine *e){
 FILE *f=fopen(bars_path,"r");if(!f){say("cannot read %s",bars_path);return 1;}
 FILE *out=NULL;if(signals_path&&!(out=fopen(signals_path,"w"))){fclose(f);return 1;}
 tb_bar b,first={0};uint64_t last=0;
 while(fscanf(f,"%"SCNu64",%lf,%lf,%lf,%lf",&b.t,&b.o,&b.h,&b.l,&b.c)==5){if(!first.t)first=b;last=b.t;}
 rewind(f);
 static tbp_state s;
 if(!first.t||!tbp_state_init(&s,first.t-1,last)){fclose(f);if(out)fclose(out);say("no bars");return 1;}
 s.max_fill=(uint64_t)c->max_gap_fill;
 unsigned long origins=0,high=0;int status=0;
 while(fscanf(f,"%"SCNu64",%lf,%lf,%lf,%lf",&b.t,&b.o,&b.h,&b.l,&b.c)==5){
  tbp_signal x;
  int closing=!tbp_in_session(&s,b.t+10);
  if(e->open&&s.last_t&&b.t-s.last_t>1440)tbp_flatten(e,c,s.last_t,s.last_close,"weekend");
  tbp_on_bar(e,c,b,closing||b.t==last);
  int got=tbp_state_push(&s,&model,&calendar,b,&x);
  if(got<0){say("rejected bar %"PRIu64,b.t);status=1;break;}
  if(!got)continue;
  origins++;high+=x.high;
  if(out)fprintf(out,"%"PRIu64",%.12f,%d,%d,%d,%d\n",x.origin,x.forecast,x.fifth,x.high,x.trend,x.band);
  double half=c->replay_spread_bps*0.5e-4,bid=x.close*(1-half),ask=x.close*(1+half);
  if(!closing&&b.t+(uint64_t)c->hold_minutes<=last&&!tbp_entry_block(e,c,&calendar,&x,x.origin,bid,ask))tbp_enter(e,c,&x,x.origin,bid,ask);
 }
 fclose(f);if(out)fclose(out);tbp_state_free(&s);
 say("replay: %lu forecasts, %lu high, %u simulated trades, net %.1f bps (after %.1f spread and %.1f fee)",
     origins,high,e->closed,e->pnl_total,c->replay_spread_bps,c->fee_bps);
 return status;
}

/* Keeps a copy of the calendar so the last release before a restart is known. */
static int refresh_calendar(const char *dir){
 char *body=get(CALENDAR);if(!body)return 0;
 int n=tbp_calendar_load_json(&calendar,body,(int64_t)(time(NULL)/60));
 if(n>0){
  char path[600];snprintf(path,sizeof path,"%s/calendar_saved.csv",dir);
  char temp[610];snprintf(temp,sizeof temp,"%s.part",path);
  FILE *f=fopen(temp,"w");
  if(f){
   for(size_t i=0;i<calendar.n;i++){
    time_t at=(time_t)calendar.e[i].minute*60;struct tm t;gmtime_r(&at,&t);char stamp[24];
    strftime(stamp,sizeof stamp,"%Y-%m-%d %H:%M:%S",&t);
    fprintf(f,"%s,%s,\"%s\"\n",stamp,calendar.e[i].currency,calendar.e[i].title);
   }
   if(!fclose(f))rename(temp,path);
  }
 }
 free(body);return n>0;
}

static int live(const char *dir,const tbp_config *c){
 char path[600];
 mkdir(dir,0700);
 snprintf(path,sizeof path,"%s/lock",dir);
 int lock=open(path,O_CREAT|O_RDWR,0600);
 if(lock<0||flock(lock,LOCK_EX|LOCK_NB)){say("another bot is using %s",dir);return 1;}
 snprintf(path,sizeof path,"%s/journal.jsonl",dir);
 static tbp_engine e;
 char flag[610];snprintf(flag,sizeof flag,"%s/damage_reported",dir);
 if(!tbp_engine_open(&e,path)){
  say("journal %s is damaged or unwritable; fix or move it first",path);
  if(access(flag,F_OK)){notify("PAPER BOT stopped: its journal is damaged or unwritable");int f=open(flag,O_CREAT|O_WRONLY,0600);if(f>=0)close(f);}
  return 1;
 }
 remove(flag);
 snprintf(path,sizeof path,"%s/calendar_saved.csv",dir);tbp_calendar_load_csv(&calendar,path);

 uint64_t now=(uint64_t)time(NULL)/60,from=now-WARMUP_DAYS*1440u;
 static tbp_state s;
 uint64_t horizon=now+730u*1440u;
 if(!tbp_state_init(&s,from,horizon)){say("cannot start");return 1;}
 s.max_fill=(uint64_t)c->max_gap_fill;
 static tb_bar batch[1000];
 uint64_t next_ms=from*60000u;time_t calendar_at=0,calendar_try=0;int warm=0,stale=0;
 tbp_signal signal_now={0};uint64_t acted=0,alert_high=0,filled_seen=0;
 time_t started=time(NULL),packet_at=0;int warm_alert=0,quiet=0,calendar_alert=0;
 say("PAPER ONLY. Warming up on %d days of candles; %u simulated trades so far, %.1f bps",WARMUP_DAYS,e.closed,e.pnl_total);
 while(!stopping){
  time_t wall=time(NULL);now=(uint64_t)wall/60;
  if(wall-calendar_try>=(calendar_at&&wall-calendar_at<6*3600?6*3600:300)){
   calendar_try=wall;
   if(refresh_calendar(dir))calendar_at=wall;else say("calendar fetch failed");
  }
  if(now+14*1440>horizon){notify("PAPER BOT: restarting to extend its market calendar");tbp_engine_close(&e);return 1;}
  char url[300];snprintf(url,sizeof url,KLINES,next_ms);
  char *body=get(url);
  int n=body?tbp_parse_klines(body,(uint64_t)wall*1000u,batch,1000):-1;
  free(body);
  int fresh=0;
  for(int i=0;i<n;i++){
   /* a weekend passed with a position open: close it at the last price before */
   if(e.open&&s.last_t&&e.since<=s.last_t&&batch[i].t-s.last_t>1440)tbp_flatten(&e,c,s.last_t,s.last_close,"weekend");
   /* minutes no quote covered: off, restarting or cut off */
   if(e.open&&batch[i].t>e.last_seen+1&&tbp_in_session(&s,batch[i].t))tbp_on_bar(&e,c,batch[i],0);
   int got=tbp_state_push(&s,&model,&calendar,batch[i],&signal_now);
   if(got<0){notify("PAPER BOT: a candle was rejected; restarting is needed");tbp_engine_close(&e);return 1;}
   if(got){fresh=1;packet_at=wall;}
   next_ms=batch[i].t*60000u;
  }
  if(n==1000)continue; /* still catching up */
  if(n<0)say("candle fetch failed");
  if(n>=0&&!warm){
   warm=1;
   say("ready: %zu candles, %zu releases known%s",s.total,calendar.n,s.total<TBP_AVG_BARS?" (less than 20 days of history)":"");
  }
  int open_market=tbp_in_session(&s,now);
  int late=warm&&open_market&&now>s.last_t+3;
  if(late&&!stale)notify("PAPER BOT: market data is stale; no new entries");
  stale=late;
  if(!warm&&!warm_alert&&wall-started>900){notify("PAPER BOT: no market data since start");warm_alert=1;}
  if(warm&&s.filled!=filled_seen){say("carried %"PRIu64" missing minutes forward",s.filled-filled_seen);filled_seen=s.filled;}
  if(warm&&!packet_at)packet_at=wall;
  if(!open_market)packet_at=warm?wall:0;
  int silent=warm&&open_market&&wall-packet_at>1800;
  if(silent&&!quiet)notify("PAPER BOT: no forecasts for 30 minutes (gap in candles or history too short)");
  quiet=silent;
  int calendar_old=wall-(calendar_at?calendar_at:started)>CALENDAR_MAX_AGE;
  if(calendar_old&&!calendar_alert)notify("PAPER BOT: release calendar unavailable for 24 hours; no new entries");
  calendar_alert=calendar_old;

  double bid=0,ask=0;int quoted=0;
  char *quote=get(QUOTE);if(quote){quoted=tbp_parse_quote(quote,&bid,&ask);free(quote);}
  snprintf(path,sizeof path,"%s/KILL",dir);int killed=!access(path,F_OK);
  /* flat before the weekend, and never held while the market is shut */
  int closing=!tbp_in_session(&s,now+10);
  if(warm&&!open_market&&e.open&&!tbp_in_session(&s,s.last_t+11)&&tbp_flatten(&e,c,now,s.last_close,killed?"kill":"market closed"))notify("PAPER close: market closed");
  if(warm&&quoted&&open_market&&tbp_on_quote(&e,c,now,bid,ask,killed||closing)){
   char text[200];snprintf(text,sizeof text,"PAPER close: today %.1f bps, total %.1f bps over %u trades",e.pnl_today,e.pnl_total,e.closed);
   notify(text);
  }
  if(warm&&fresh&&signal_now.origin!=acted&&now<=signal_now.origin+2){
   acted=signal_now.origin;
   double vol=exp(signal_now.forecast)-0.5;
   say("forecast %.1f bps next hour (average %.1f), fifth %d%s, trend %d, entry %d",
       vol,signal_now.average_bps,signal_now.fifth+1,signal_now.high?", HIGH":"",signal_now.trend,signal_now.side);
   if(signal_now.high&&signal_now.origin>=alert_high+60){
    char text[200];snprintf(text,sizeof text,"High volatility expected next hour: %.1f bps vs %.1f average",vol,signal_now.average_bps);
    notify(text);alert_high=signal_now.origin;
   }
   const char *why=killed?"kill switch":closing?"weekend close":stale?"stale data":
    !calendar_at||wall-calendar_at>CALENDAR_MAX_AGE?"calendar unknown":
    s.last_fill&&signal_now.origin<s.last_fill+60?"recent gap in candles":!quoted?"no quote":
    tbp_entry_block(&e,c,&calendar,&signal_now,now,bid,ask);
   if(!why&&tbp_enter(&e,c,&signal_now,now,bid,ask)){
    char text[200];snprintf(text,sizeof text,"PAPER %s EUR/USDT at %.5f, stop %.5f, target %.5f",e.side>0?"buy":"sell",e.entry,e.stop,e.target);
    notify(text);
   }else if(signal_now.side)say("signal not taken: %s",why?why:"journal write failed");
  }
  if(e.failed){notify("PAPER BOT stopped: cannot write its journal");tbp_engine_close(&e);return 1;}
  for(int i=0;i<5&&!stopping;i++)sleep(1);
 }
 say("stopped; %s",e.open?"a simulated position stays open in the journal":"no open position");
 tbp_engine_close(&e);tbp_state_free(&s);return 0;
}

int main(int argc,char **argv){
 const char *model_path=NULL,*data=NULL,*config=NULL,*news=NULL,*bars=NULL,*signals=NULL;
 for(int i=1;i<argc;i+=2){
  const char **slot=!strcmp(argv[i],"--model")?&model_path:!strcmp(argv[i],"--data")?&data:!strcmp(argv[i],"--config")?&config:
   !strcmp(argv[i],"--news")?&news:!strcmp(argv[i],"--replay")?&bars:!strcmp(argv[i],"--signals")?&signals:NULL;
  if(!slot||i+1>=argc){fprintf(stderr,"usage: paper_bot --model FILE (--data DIR | --replay BARS --news CSV) [--config FILE] [--news CSV] [--signals OUT]\n");return 2;}
  *slot=argv[i+1];
 }
 if(!model_path||(!data&&!bars)){fprintf(stderr,"--model and --data or --replay are required\n");return 2;}
 if(!tbp_model_load(&model,model_path)){say("cannot load model %s",model_path);return 2;}
 tbp_config c=tbp_default_config();
 if(config){if(!tbp_config_load(&c,config)){say("bad config %s",config);return 2;}load_notify(config);}
 if(news&&tbp_calendar_load_csv(&calendar,news)<0){say("cannot read %s",news);return 2;}
 struct sigaction a={0};a.sa_handler=stop;sigaction(SIGINT,&a,NULL);sigaction(SIGTERM,&a,NULL);signal(SIGPIPE,SIG_IGN);
 if(!bars)return live(data,&c);
 static tbp_engine e;char path[600];
 if(data){mkdir(data,0700);snprintf(path,sizeof path,"%s/replay_journal.jsonl",data);remove(path);}
 if(!tbp_engine_open(&e,data?path:NULL)){say("cannot open journal");return 1;}
 int status=replay(bars,signals,&c,&e);tbp_engine_close(&e);return status;
}
