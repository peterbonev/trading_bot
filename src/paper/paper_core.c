/* Model, release schedule and causal features of the paper bot. Mirrors
 * research/dse18 (risk18, tight18, newsvol18, screen18, highvol18); the parity
 * test compares the forecasts. */
#include "paper.h"
#include <inttypes.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>

static const int size_fields[6]={2,3,51,52,53,54},log_fields[4]={2,3,51,54};

int tbp_model_load(tbp_model *m,const char *path){
 FILE *f=fopen(path,"r");if(!f)return 0;
 unsigned long rows;int n=0,ok=0;
 memset(m,0,sizeof *m);
 if(fscanf(f,"TBPAPER1 %lu edges %lf %lf %lf %lf",&rows,&m->edges[0],&m->edges[1],&m->edges[2],&m->edges[3])!=5)goto end;
 if(fscanf(f," linear %d %lf",&n,&m->intercept)!=2||n!=TBP_LINEAR)goto end;
 for(int i=0;i<TBP_LINEAR;i++)if(fscanf(f,"%lf %lf %lf",&m->mean[i],&m->sd[i],&m->coef[i])!=3||!(m->sd[i]>0))goto end;
 if(fscanf(f," trees %d %lf",&m->n_trees,&m->baseline)!=2||m->n_trees<1||m->n_trees>TBP_MAX_TREES)goto end;
 for(int t=0;t<m->n_trees;t++){
  if(fscanf(f," tree %d",&m->n_nodes[t])!=1||m->n_nodes[t]<1||m->n_nodes[t]>TBP_MAX_NODES)goto end;
  for(int i=0;i<m->n_nodes[t];i++){
   tbp_node *q=&m->node[t][i];
   if(fscanf(f,"%d %d %lf %d %d %d %lf",&q->leaf,&q->feature,&q->threshold,&q->missing_left,&q->left,&q->right,&q->value)!=7)goto end;
   /* children must lie further on, so a prediction always terminates */
   if(!q->leaf&&(q->feature<0||q->feature>=TBP_TREE_IN||q->left<=i||q->right<=i||q->left>=m->n_nodes[t]||q->right>=m->n_nodes[t]))goto end;
  }
 }
 ok=1;
end:
 fclose(f);return ok;
}

double tbp_model_predict(const tbp_model *m,const double simple[TBP_SIMPLE],const float ratios[TB_FRAMES][TB_RATIO_WIDTH],const double news[TBP_NEWS]){
 double x[TBP_LINEAR],z[TBP_TREE_IN];int k=0;
 for(int i=0;i<TBP_SIMPLE;i++)x[k++]=simple[i];
 for(int f=0;f<TB_FRAMES;f++)for(int i=0;i<4;i++){
  double v=ratios[f][log_fields[i]];x[k++]=v>0?log(v+1e-9):-12.0;
 }
 for(int i=0;i<TBP_NEWS;i++)x[k++]=news[i];
 double y=m->intercept;for(int i=0;i<TBP_LINEAR;i++)y+=m->coef[i]*(x[i]-m->mean[i])/m->sd[i];
 k=0;
 for(int i=0;i<TBP_SIMPLE;i++)z[k++]=simple[i];
 for(int f=0;f<TB_FRAMES;f++)for(int i=0;i<6;i++)z[k++]=ratios[f][size_fields[i]];
 for(int i=0;i<TBP_NEWS;i++)z[k++]=news[i];
 y+=m->baseline;
 for(int t=0;t<m->n_trees;t++){
  int i=0;
  while(!m->node[t][i].leaf){
   const tbp_node *q=&m->node[t][i];double v=z[q->feature];
   i=(isnan(v)?q->missing_left:v<=q->threshold)?q->left:q->right;
  }
  y+=m->node[t][i].value;
 }
 return y;
}

/* ---- release schedule ---- */
int64_t tbp_days_from_civil(int y,int m,int d){
 y-=m<=2;int64_t era=(y>=0?y:y-399)/400;unsigned yoe=(unsigned)(y-era*400);
 unsigned doy=(153u*(unsigned)(m+(m>2?-3:9))+2)/5+(unsigned)d-1,doe=yoe*365+yoe/4-yoe/100+doy;
 return era*146097+(int64_t)doe-719468;
}
static size_t lower(const tbp_calendar *c,int64_t minute){
 size_t a=0,z=c->n;while(a<z){size_t mid=(a+z)/2;if(c->e[mid].minute<minute)a=mid+1;else z=mid;}return a;
}
int tbp_calendar_add(tbp_calendar *c,int64_t minute,const char *currency,const char *title){
 tbp_event e={.minute=minute};
 snprintf(e.currency,sizeof e.currency,"%s",currency);snprintf(e.title,sizeof e.title,"%s",title);
 size_t at=lower(c,minute);
 for(size_t i=at;i<c->n&&c->e[i].minute==minute;i++)if(!strcmp(c->e[i].currency,e.currency)&&!strcmp(c->e[i].title,e.title))return 1;
 if(c->n==TBP_MAX_EVENTS){ /* drop the oldest */
  if(!at)return 1;
  memmove(c->e,c->e+1,(c->n-1)*sizeof *c->e);c->n--;at--;
 }
 memmove(c->e+at+1,c->e+at,(c->n-at)*sizeof *c->e);c->e[at]=e;c->n++;return 1;
}
static int major(const char *t){
 static const char *const key[]={"Federal Funds Rate","Main Refinancing Rate","CPI","Non-Farm Employment Change","FOMC","ECB Press"};
 for(size_t i=0;i<sizeof key/sizeof *key;i++)if(strstr(t,key[i]))return 1;
 return 0;
}
void tbp_calendar_news(const tbp_calendar *c,int64_t origin,double out[TBP_NEWS]){
 size_t at=lower(c,origin),end=lower(c,origin+60);
 double usd=0,eur=0,big=0;
 for(size_t i=at;i<end;i++){
   if(!strcmp(c->e[i].currency,"USD"))usd=1;
  if(!strcmp(c->e[i].currency,"EUR"))eur=1;
  if(major(c->e[i].title))big=1;
 }
 double ahead=at<c->n?(double)(c->e[at].minute-origin):1e6,behind=at?(double)(origin-c->e[at-1].minute):1e6;
 out[0]=usd;out[1]=eur;out[2]=big;out[3]=(double)(end-at);
 out[4]=log1p(ahead<1e4?ahead:1e4);out[5]=log1p(behind<1e4?behind:1e4);
}
int tbp_calendar_blackout(const tbp_calendar *c,int64_t now,int before,int after){
 size_t i=lower(c,now-after);return i<c->n&&c->e[i].minute<=now+before;
}
static int usable(const char *currency){return !strcmp(currency,"EUR")||!strcmp(currency,"USD");}
int tbp_calendar_load_csv(tbp_calendar *c,const char *path){
 FILE *f=fopen(path,"r");if(!f)return -1;
 char line[512];int n=0;
 while(fgets(line,sizeof line,f)){
  int y,mo,d,h,mi,s,used=0;char currency[4];
  if(sscanf(line,"%d-%d-%d %d:%d:%d,%3[A-Z],%n",&y,&mo,&d,&h,&mi,&s,currency,&used)!=7||!used||!usable(currency))continue;
  char title[60];size_t k=0;const char *p=line+used;int quoted=*p=='"';p+=quoted;
  while(*p&&*p!='\n'&&*p!=(quoted?'"':',')&&k<sizeof title-1)title[k++]=*p++;
  title[k]=0;
  tbp_calendar_add(c,tbp_days_from_civil(y,mo,d)*1440+h*60+mi,currency,title);n++;
 }
 fclose(f);return n;
}
/* Value of "key":"..." inside [a,z), with \x unescaped. */
static int field(const char *a,const char *z,const char *key,char *out,size_t n){
 char want[32];snprintf(want,sizeof want,"\"%s\"",key);
 const char *p=strstr(a,want);if(!p||p>=z)return 0;
 p+=strlen(want);while(p<z&&(*p==' '||*p==':'))p++;
 if(*p!='"')return 0;
 size_t k=0;for(p++;p<z&&*p!='"';p++){if(*p=='\\'&&p+1<z)p++;if(k+1<n)out[k++]=*p;}
 out[k]=0;return p<z;
}
int tbp_calendar_load_json(tbp_calendar *c,const char *text,int64_t now){
 const char *p=text;while(*p==' '||*p=='\n'||*p=='\r'||*p=='\t')p++;
 if(*p!='[')return -1;
 int n=0;
 while((p=strchr(p,'{'))){
  const char *z=p+1;int quoted=0;
  for(;*z&&(quoted||*z!='}');z++){if(*z=='\\'&&z[1])z++;else if(*z=='"')quoted=!quoted;}
  if(!*z)return -1;
  char title[60],country[8],impact[16],date[40];
  int named=field(p,z,"title",title,sizeof title)&&field(p,z,"country",country,sizeof country)&&
    field(p,z,"impact",impact,sizeof impact);
  int ours=named&&usable(country)&&!strcmp(impact,"High"),dated=0;
  int y,mo,d,h,mi,s,oh,om;char sign;int64_t minute=0;
  if(named&&field(p,z,"date",date,sizeof date)&&
     sscanf(date,"%d-%d-%dT%d:%d:%d%c%d:%d",&y,&mo,&d,&h,&mi,&s,&sign,&oh,&om)==9&&(sign=='+'||sign=='-')){
   int64_t local=tbp_days_from_civil(y,mo,d)*1440+h*60+mi,offset=oh*60+om;
   minute=sign=='+'?local-offset:local+offset;dated=1;
  }
  if(ours&&!dated)return -1;
  if(dated&&minute>now-8*1440&&minute<now+8*1440){n++;if(ours)tbp_calendar_add(c,minute,country,title);}
  p=z+1;
 }
 return n;
}

/* ---- public market data ---- */
/* Kline rows are [openTime,"o","h","l","c",...,]. Returns bars or -1. */
int tbp_parse_klines(const char *p,uint64_t now_ms,tb_bar *out,int max){
 if(*p!='[')return -1;
 p++;int n=0;
 while(n<max&&(p=strchr(p,'['))){
  uint64_t open_ms,close_ms;double o,h,l,c;char volume[40];
  if(sscanf(p,"[%"SCNu64",\"%lf\",\"%lf\",\"%lf\",\"%lf\",\"%39[^\"]\",%"SCNu64,&open_ms,&o,&h,&l,&c,volume,&close_ms)!=7)return -1;
  p++;
  /* trust a candle only once the exchange has started a later one, or a minute on */
  if(close_ms+2000<now_ms&&(strchr(p,'[')||close_ms+60000<now_ms))out[n++]=(tb_bar){open_ms/60000+1,o,h,l,c};
 }
 return n;
}
int tbp_parse_quote(const char *body,double *bid,double *ask){
 const char *b=strstr(body,"\"bidPrice\":\""),*a=strstr(body,"\"askPrice\":\"");
 return b&&a&&sscanf(b+12,"%lf",bid)==1&&sscanf(a+12,"%lf",ask)==1&&*bid>0&&*ask>=*bid;
}

/* ---- sessions ---- */
static int nth_sunday(int year,int month,int nth){
 int64_t first=tbp_days_from_civil(year,month,1);int weekday=(int)((first+3)%7); /* Monday=0 */
 return (int)first+(6-weekday)+7*(nth-1);
}
static int year_of(int64_t days){int y=(int)(1970+days/366);while(tbp_days_from_civil(y+1,1,1)<=days)y++;return y;}
/* 17:00 New York on a Sunday or Friday, as UTC epoch minutes. */
static uint64_t five_pm(int64_t day){
 int y=year_of(day);int dst=day>=nth_sunday(y,3,2)&&day<nth_sunday(y,11,1);
 return (uint64_t)day*1440+(dst?21:22)*60;
}
size_t tbp_fx_sessions(uint64_t first,uint64_t last,tb_open_interval *out,size_t max){
 int64_t day=(int64_t)(first/1440)-8,end=(int64_t)(last/1440)+8;size_t n=0;
 for(;day<=end&&n<max;day++){
  if((day+3)%7!=6)continue;
  tb_open_interval x={five_pm(day),five_pm(day+5)};
  if(x.end>first&&x.start<last)out[n++]=x;
 }
 return n;
}
int tbp_state_init(tbp_state *s,uint64_t first,uint64_t last){
 memset(s,0,sizeof *s);
 size_t max=(size_t)((last-first)/10080)+8;
 s->sessions=malloc(max*sizeof *s->sessions);s->returns=malloc(2*TBP_HISTORY*sizeof *s->returns);
 if(s->sessions&&s->returns)s->n_sessions=tbp_fx_sessions(first,last,s->sessions,max);
 if(!s->n_sessions||!tb_cal_observer_init(&s->observer,s->sessions,s->n_sessions,s->sessions[0].start,s->sessions[s->n_sessions-1].end,1803)){tbp_state_free(s);return 0;}
 s->frame[0].minutes=5;s->frame[1].minutes=60;s->frame[2].minutes=240;
 return 1;
}
void tbp_state_free(tbp_state *s){free(s->sessions);free(s->returns);s->sessions=NULL;s->returns=NULL;s->n_sessions=0;}
int tbp_in_session(const tbp_state *s,uint64_t t){
 size_t a=0,z=s->n_sessions;while(a<z){size_t mid=(a+z)/2;if(s->sessions[mid].start<t)a=mid+1;else z=mid;}
 return a&&t<=s->sessions[a-1].end;
}

/* ---- timeframe signals ---- */
static void finish(tbp_frame *f){
 f->open=0;f->count++;
 if(f->count==1){f->fast=f->slow=f->c;}
 else{
  double move=f->c-f->prev_c,up=move>0?move:0,down=move<0?-move:0;
  f->fast+=2.0/13*(f->c-f->fast);f->slow+=2.0/49*(f->c-f->slow);
  if(!f->has_diff){f->gain=up;f->loss=down;f->has_diff=1;}
  else{f->gain+=(up-f->gain)/14;f->loss+=(down-f->loss)/14;}
 }
 f->prev_c=f->c;
 f->closes[(f->count-1)%20]=f->c;f->highs[(f->count-1)%21]=f->h;f->lows[(f->count-1)%21]=f->l;
}
static void frame_push(tbp_frame *f,tb_bar b){
 uint64_t bucket=(b.t-1)/f->minutes;
 if(f->open&&bucket!=f->bucket)finish(f);
 if(!f->open){f->open=1;f->bucket=bucket;f->h=b.h;f->l=b.l;}
 if(b.h>f->h)f->h=b.h;
 if(b.l<f->l)f->l=b.l;
 f->c=b.c;
 if(b.t==(bucket+1)*f->minutes)finish(f);
}
static int sign(double x){return x>0?1:x<0?-1:0;}
static int ma_cross(const tbp_frame *f){return f->count>60?sign(f->fast-f->slow):0;}
static int band_break(const tbp_frame *f){
 if(f->count<=60)return 0;
 double mean=0,var=0;for(int i=0;i<20;i++)mean+=f->closes[i];
 mean/=20;for(int i=0;i<20;i++)var+=(f->closes[i]-mean)*(f->closes[i]-mean);
 double sd=sqrt(var/19);return (f->c>mean+2*sd)-(f->c<mean-2*sd);
}

static double trailing(const double *returns,size_t n,size_t w){
 double q=0;for(size_t i=n-w;i<n;i++)q+=returns[i]*returns[i];return q;
}
static int push(tbp_state *s,const tbp_model *m,const tbp_calendar *c,tb_bar b,tbp_signal *out){
 if(s->last_t&&b.t<=s->last_t)return -1;
 if(!tbp_in_session(s,b.t))return 0;
 if(!tb_cal_observer_push(&s->observer,b,b.t))return -1;
 if(s->n==2*TBP_HISTORY){memmove(s->returns,s->returns+TBP_HISTORY,TBP_HISTORY*sizeof *s->returns);s->n=TBP_HISTORY;}
 s->returns[s->n++]=(double)(float)(s->total?1e4*(log(b.c)-log(s->last_close)):0);
 s->total++;s->last_close=b.c;s->last_t=b.t;
 for(int i=0;i<3;i++)frame_push(&s->frame[i],b);
 if(b.t%TBP_STRIDE||s->total<960)return 0;
 tb_cal_packet p;if(!tb_cal_observer_packet(&s->observer,50,&p))return 0;

 static const size_t windows[5]={5,15,60,240,960};
 double simple[TBP_SIMPLE],news[TBP_NEWS];float ratios[TB_FRAMES][TB_RATIO_WIDTH];
 for(int i=0;i<5;i++)simple[i]=log(sqrt(trailing(s->returns,s->n,windows[i])/(double)windows[i])+0.05);
 const double pi=3.14159265358979323846,day=2*pi*(double)(b.t%1440)/1440;
 simple[5]=sin(day);simple[6]=cos(day);simple[7]=sin(2*day);simple[8]=cos(2*day);simple[9]=(double)((b.t/1440+3)%7);
 for(int f=0;f<TB_FRAMES;f++)for(unsigned i=0;i<TB_RATIO_WIDTH;i++)
  ratios[f][i]=(p.ratios.frame[f].mask>>i&1)?(float)p.ratios.frame[f].v[i]:NAN;
 tbp_calendar_news(c,(int64_t)b.t,news);

 /* mean 60-bar volatility over the last 20 days of bars */
 size_t have=s->total<TBP_AVG_BARS+59?s->n:TBP_AVG_BARS+59;
 if(have>s->n)have=s->n;
 const double *r=s->returns+s->n-have;double q=0,sum=0;size_t count=0;
 for(size_t i=0;i<have;i++){
  q+=r[i]*r[i];if(i>=60)q-=r[i-60]*r[i-60];
  if(i>=59){sum+=sqrt(q>0?q:0);count++;}
 }
 *out=(tbp_signal){.origin=b.t,.close=b.c};
 out->forecast=tbp_model_predict(m,simple,(const float (*)[TB_RATIO_WIDTH])ratios,news);
 out->average_bps=count>=1440?sum/(double)count:NAN;
 out->high=count>=1440&&out->forecast>=log(1.5*out->average_bps+0.5);
 for(int i=0;i<4;i++)out->fifth+=m->edges[i]<out->forecast;
 int h1=ma_cross(&s->frame[1]),h4=ma_cross(&s->frame[2]);
 out->trend=h1==h4?h1:0;out->band=band_break(&s->frame[0]);
 out->side=out->trend&&out->band==-out->trend?out->trend:0;
 return 1;
}

int tbp_state_push(tbp_state *s,const tbp_model *m,const tbp_calendar *c,tb_bar b,tbp_signal *out){
 if(s->last_t&&s->max_fill&&b.t>s->last_t+1&&b.t-s->last_t<7*1440&&tbp_in_session(s,b.t)){
  uint64_t missing=0;
  for(uint64_t t=s->last_t+1;t<b.t&&missing<=s->max_fill;t++)missing+=(uint64_t)tbp_in_session(s,t);
  if(missing&&missing<=s->max_fill){
   double p=s->last_close;
   for(uint64_t t=s->last_t+1;t<b.t;t++){
    tbp_signal unused;
    if(!tbp_in_session(s,t))continue;
    if(push(s,m,c,(tb_bar){t,p,p,p,p},&unused)<0)return -1;
    s->filled++;s->last_fill=t;
   }
  }
 }
 return push(s,m,c,b,out);
}
