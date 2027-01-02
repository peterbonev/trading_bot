/* Simulated position, hard limits and an append-only journal. Nothing here can
 * reach a broker. */
#define _POSIX_C_SOURCE 200809L
#include "paper.h"
#include <fcntl.h>
#include <inttypes.h>
#include <math.h>
#include <stdarg.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

tbp_config tbp_default_config(void){
 return (tbp_config){.target_mid=15,.target_high=30,.max_spread_bps=1.5,.max_daily_loss_bps=60,.fee_bps=2,
  .replay_spread_bps=1,.max_gap_fill=10,.hold_minutes=240,.blackout_before=30,.blackout_after=5,.max_trades_day=6};
}
/* key=value lines; an unknown key or an out-of-range value rejects the file. */
int tbp_config_load(tbp_config *c,const char *path){
 FILE *f=fopen(path,"r");if(!f)return 0;
 struct{const char *name;double *d;int *i;double low,high;}key[]={
  {"target_mid_bps",&c->target_mid,0,5,100},{"target_high_bps",&c->target_high,0,5,200},
  {"max_spread_bps",&c->max_spread_bps,0,0.1,5},{"max_daily_loss_bps",&c->max_daily_loss_bps,0,1,500},
  {"fee_bps",&c->fee_bps,0,0,20},{"replay_spread_bps",&c->replay_spread_bps,0,0,20},
  {"hold_minutes",0,&c->hold_minutes,5,1440},{"blackout_before_minutes",0,&c->blackout_before,0,240},
  {"blackout_after_minutes",0,&c->blackout_after,0,240},{"max_trades_per_day",0,&c->max_trades_day,0,50},
  {"max_gap_fill_minutes",0,&c->max_gap_fill,0,30}};
 char line[200];int ok=1;
 while(ok&&fgets(line,sizeof line,f)){
  if(line[0]=='#'||line[0]=='\n'||!strncmp(line,"notify_url=",11))continue;
  char name[40];double v;ok=0;
  if(sscanf(line,"%39[a-z_]=%lf",name,&v)!=2)break;
  for(size_t i=0;i<sizeof key/sizeof *key;i++)if(!strcmp(name,key[i].name)&&v>=key[i].low&&v<=key[i].high){
   if(key[i].d)*key[i].d=v;else *key[i].i=(int)v;
   ok=1;
  }
 }
 fclose(f);return ok;
}

static void roll(tbp_engine *e,uint64_t now){
 int64_t day=(int64_t)(now/1440);
 if(day!=e->day){e->day=day;e->trades_today=0;e->pnl_today=0;}
}
static void apply_open(tbp_engine *e,uint64_t t,int side,int high,double entry,double stop,double target){
 roll(e,t);e->open=1;e->side=side;e->high=high;e->since=t;e->last_seen=t;e->entry=entry;e->stop=stop;e->target=target;e->trades_today++;
}
static void apply_close(tbp_engine *e,uint64_t t,double net){
 roll(e,t);e->open=0;e->pnl_today+=net;e->pnl_total+=net;e->closed++;
}
/* One write per record. A failure removes the partial record and latches. */
static int record(tbp_engine *e,const char *format,...){
 if(e->failed)return 0;
 if(!e->journaled)return 1;
 char line[320];va_list a;va_start(a,format);int n=vsnprintf(line,sizeof line,format,a);va_end(a);
 struct stat before;
 if(n>0&&n<(int)sizeof line&&!fstat(e->fd,&before)){
  if(write(e->fd,line,(size_t)n)==n&&!fsync(e->fd))return 1;
  if(ftruncate(e->fd,before.st_size)){}
 }
 e->failed=1;return 0;
}

int tbp_engine_open(tbp_engine *e,const char *path){
 memset(e,0,sizeof *e);if(!path)return 1;
 FILE *f=fopen(path,"r");
 if(f){
  char line[300];
  while(fgets(line,sizeof line,f)){
   uint64_t t;int side,high;double a,b,c;
   if(!strchr(line,'\n'))goto bad; /* a torn last line needs a person to look */
   if(sscanf(line,"{\"event\":\"open\",\"minute\":%"SCNu64",\"side\":%d,\"high\":%d,\"entry\":%lf,\"stop\":%lf,\"target\":%lf}",&t,&side,&high,&a,&b,&c)==6){
    if(e->open||(side!=1&&side!=-1))goto bad;
    apply_open(e,t,side,high,a,b,c);
   }else if(sscanf(line,"{\"event\":\"close\",\"minute\":%"SCNu64",\"price\":%lf,\"net_bps\":%lf",&t,&a,&b)==3){
    if(!e->open)goto bad;
    apply_close(e,t,b);
   }else goto bad;
  }
  fclose(f);
 }
 e->fd=open(path,O_WRONLY|O_APPEND|O_CREAT,0600);e->journaled=e->fd>=0;return e->journaled;
bad:
 fclose(f);return 0;
}
void tbp_engine_close(tbp_engine *e){if(e->journaled)close(e->fd);e->journaled=0;}

const char *tbp_entry_block(const tbp_engine *e,const tbp_config *c,const tbp_calendar *cal,const tbp_signal *s,uint64_t now,double bid,double ask){
 int today=(int64_t)(now/1440)==e->day;
 if(!s->side)return "no signal";
 if(!s->high&&s->fifth!=2&&s->fifth!=3)return "volatility not middle, fourth or high";
 if(e->open)return "position open";
 if(!(bid>0)||!(ask>=bid))return "bad quote";
 if(1e4*(ask-bid)/bid>c->max_spread_bps)return "spread too wide";
 if(tbp_calendar_blackout(cal,(int64_t)now,c->blackout_before,c->blackout_after))return "release window";
 if(today&&e->trades_today>=c->max_trades_day)return "daily trade limit";
 if(!c->max_trades_day)return "daily trade limit";
 if(today&&e->pnl_today<=-c->max_daily_loss_bps)return "daily loss limit";
 return NULL;
}
int tbp_enter(tbp_engine *e,const tbp_config *c,const tbp_signal *s,uint64_t now,double bid,double ask){
 if(e->open||!s->side)return 0;
 double entry=s->side>0?ask:bid,bps=s->high?c->target_high:c->target_mid;
 double stop=entry*(1-s->side*bps*1e-4),target=entry*(1+s->side*bps*1e-4);
 if(!record(e,"{\"event\":\"open\",\"minute\":%"PRIu64",\"side\":%d,\"high\":%d,\"entry\":%.10g,\"stop\":%.10g,\"target\":%.10g}\n",now,s->side,s->high,entry,stop,target))return 0;
 apply_open(e,now,s->side,s->high,entry,stop,target);return 1;
}
static int leave(tbp_engine *e,const tbp_config *c,uint64_t now,double price,const char *why){
 double net=1e4*e->side*(price-e->entry)/e->entry-c->fee_bps;
 if(!record(e,"{\"event\":\"close\",\"minute\":%"PRIu64",\"price\":%.10g,\"net_bps\":%.4f,\"why\":\"%s\"}\n",now,price,net,why))return 0;
 apply_close(e,now,net);return 1;
}
int tbp_flatten(tbp_engine *e,const tbp_config *c,uint64_t now,double price,const char *why){
 if(!e->open||!(price>0))return 0;
 return leave(e,c,now,price*(1-e->side*c->replay_spread_bps*0.5e-4),why);
}
int tbp_on_quote(tbp_engine *e,const tbp_config *c,uint64_t now,double bid,double ask,int force){
 if(!e->open||!(bid>0)||!(ask>=bid))return 0;
 double exit=e->side>0?bid:ask;e->last_seen=now;
 if(e->side*(exit-e->stop)<=0)return leave(e,c,now,exit,"stop");
 if(e->side*(exit-e->target)>=0)return leave(e,c,now,e->target,"target");
 if(force)return leave(e,c,now,exit,"forced");
 if(now>=e->since+(uint64_t)c->hold_minutes)return leave(e,c,now,exit,"time");
 return 0;
}
/* Bars are mid or trade prices; half the assumed spread is charged on exit. */
int tbp_on_bar(tbp_engine *e,const tbp_config *c,tb_bar b,int last){
 if(!e->open||b.t<=e->last_seen)return 0;
 e->last_seen=b.t;
 double half=c->replay_spread_bps*0.5e-4,k=1-e->side*half;
 double worst=(e->side>0?b.l:b.h)*k,best=(e->side>0?b.h:b.l)*k,open=b.o*k;
 if(e->side*(worst-e->stop)<=0)return leave(e,c,b.t,e->side*(open-e->stop)>0?e->stop:open,"stop");
 if(e->side*(best-e->target)>=0)return leave(e,c,b.t,e->target,"target");
 if(last||b.t>=e->since+(uint64_t)c->hold_minutes)return leave(e,c,b.t,b.c*k,"time");
 return 0;
}
