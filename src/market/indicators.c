#include "trading_bot/calendar_indicators.h"
#include <math.h>
#include <string.h>
const unsigned tb_frame_minutes[TB_FRAMES]={1,5,15,30,60,240};
static int valid(tb_bar b){return b.t&&b.t<=UINT64_MAX-240&&isfinite(b.o)&&isfinite(b.h)&&isfinite(b.l)&&isfinite(b.c)&&b.l>=1e-100&&b.l<=fmin(b.o,b.c)&&b.h>=fmax(b.o,b.c)&&b.h<=1e100;}
static double wild(tb_wilder *w,double x){if(w->n<14){w->value+=x;if(++w->n<14)return NAN;w->value/=14;}else w->value+=(x-w->value)/14;return w->value;}
static int sign(double x){return (x>0)-(x<0);}
static double body(tb_bar b){return fabs(b.c-b.o);}
static unsigned patterns(const tb_bar *b,unsigned n){
 tb_bar c=b[n-1]; unsigned p=0; double r=c.h-c.l;
 if(r>0&&body(c)<=.1*r)p|=TB_DOJI;
 if(n>=2){tb_bar a=b[n-2];if(a.c<a.o&&c.c>c.o&&c.o<=a.c&&c.c>=a.o)p|=TB_BULL_ENGULF;if(a.c>a.o&&c.c<c.o&&c.o>=a.c&&c.c<=a.o)p|=TB_BEAR_ENGULF;}
 if(n>=3){tb_bar a=b[n-3],m=b[n-2];if(body(a)>0&&body(m)<=.3*body(a)&&body(c)>=.5*body(a)){if(a.c<a.o&&c.c>c.o&&m.c<=a.c&&c.c>(a.o+a.c)/2)p|=TB_MORNING_STAR;if(a.c>a.o&&c.c<c.o&&m.c>=a.c&&c.c<(a.o+a.c)/2)p|=TB_EVENING_STAR;}}
 if(n>=4){int up=1,down=1;for(unsigned i=n-4;i<n;i++){up&=b[i].c>b[i].o;down&=b[i].c<b[i].o;if(i>n-4){up&=b[i].c>b[i-1].c;down&=b[i].c<b[i-1].c;}}if(up)p|=TB_FOUR_UP;if(down)p|=TB_FOUR_DOWN;}
 if(n>=5){tb_bar a=b[n-5];int inside=1;for(unsigned i=n-4;i<n-1;i++)if(b[i].h>a.h||b[i].l<a.l)inside=0;if(inside&&a.c>a.o&&c.c>c.o&&c.c>a.h)p|=TB_RISING_THREE;if(inside&&a.c<a.o&&c.c<c.o&&c.c<a.l)p|=TB_FALLING_THREE;}
 return p;
}
static void advance(tb_frame_state *s,tb_bar b,unsigned step,int trading){
 tb_indicators old=s->last,z={0};tb_bar prev={0};if(s->used)prev=s->bars[s->used-1];
 if(s->used==TB_HISTORY){memmove(s->bars,s->bars+1,(TB_HISTORY-1)*sizeof(tb_bar));s->used--;}
 s->bars[s->used++]=b;unsigned n=s->used;z.at=b.t;z.count=old.count+1;z.consecutive=old.at&&(trading||b.t-old.at==step)?old.consecutive+1:1;z.close=b.c;
 z.macd=z.rsi=z.roc=z.adx=z.atr=z.bb_mean=z.bb_sd=z.lower=z.upper=NAN;for(unsigned i=0;i<3;i++)z.momentum[i]=NAN;for(unsigned i=0;i<4;i++)z.ma[i]=NAN;
 const unsigned periods[3]={12,26,50};for(unsigned i=0;i<3;i++)s->ema[i]=old.count?s->ema[i]+2.0/(periods[i]+1)*(b.c-s->ema[i]):b.c;
 if(z.count>=26){double v=s->ema[0]-s->ema[1];s->signal=s->macd_n?s->signal+.2*(v-s->signal):v;if(s->macd_n<9)s->macd_n++;if(s->macd_n>=9)z.macd=v-s->signal;}
 if(n>=13)z.roc=100*(b.c/s->bars[n-13].c-1);
 if(old.count){double delta=b.c-prev.c,u=b.h-prev.h,v=prev.l-b.l;z.atr=wild(s->w,fmax(b.h-b.l,fmax(fabs(b.h-prev.c),fabs(b.l-prev.c))));double plus=wild(s->w+1,u>fmax(v,0)?u:0),minus=wild(s->w+2,v>fmax(u,0)?v:0);double g=wild(s->w+3,fmax(delta,0)),loss=wild(s->w+4,fmax(-delta,0));if(isfinite(g))z.rsi=g==0&&loss==0?50:loss==0?100:100-100/(1+g/loss);if(isfinite(plus)){z.di=sign(plus-minus);z.adx=wild(s->w+5,plus+minus?100*fabs(plus-minus)/(plus+minus):0);}}
 if(z.count>=50)z.regime=s->ema[0]>s->ema[1]&&b.c>s->ema[2]?1:s->ema[0]<s->ema[1]&&b.c<s->ema[2]?-1:0;
 if(n>=20){double m=0,v=0;for(unsigned i=n-20;i<n;i++)m+=s->bars[i].c;m/=20;for(unsigned i=n-20;i<n;i++){double d=s->bars[i].c-m;v+=d*d;}z.bb_mean=m;z.bb_sd=sqrt(v/20);z.lower=m-2*z.bb_sd;z.upper=m+2*z.bb_sd;}
 if(z.consecutive>=2&&isfinite(z.macd)&&isfinite(z.rsi)&&isfinite(z.roc)&&isfinite(old.macd)&&isfinite(old.rsi)&&isfinite(old.roc)){z.momentum[0]=z.macd-old.macd;z.momentum[1]=z.rsi-old.rsi;z.momentum[2]=z.roc-old.roc;}
 uint64_t end=b.t/(5*step)*(5*step);unsigned j=n;while(j&&s->bars[j-1].t>end)j--;if(j>=5&&end>=4*step){double h=0,l=INFINITY;int ok=1;for(unsigned i=0;i<5;i++){tb_bar x=s->bars[j-5+i];if(x.t!=end-(4-i)*step)ok=0;h=fmax(h,x.h);l=fmin(l,x.l);}if(ok&&h>l){double p=(h+l+s->bars[j-1].c)/3,d=h-l;z.pivot_valid=1;z.pivot[0]=p;const double r[3]={.382,.618,1};for(unsigned i=0;i<3;i++){z.pivot[i+1]=p+r[i]*d;z.pivot[i+4]=p-r[i]*d;}}}
 const unsigned ma[4]={25,50,100,200};for(unsigned i=0;i<4;i++)if(z.consecutive>=ma[i]&&n>=ma[i]){double m=0;for(unsigned j2=n-ma[i];j2<n;j2++)m+=s->bars[j2].c;z.ma[i]=m/ma[i];z.ma_mask|=1u<<i;}
 unsigned bit=0;for(unsigned i=0;i<4;i++)for(unsigned j2=i+1;j2<4;j2++,bit++){unsigned mask=(1u<<i)|(1u<<j2);if(z.consecutive>=2&&(z.ma_mask&mask)==mask&&(old.ma_mask&mask)==mask){if(old.ma[i]<=old.ma[j2]&&z.ma[i]>z.ma[j2])z.ma_cross_up|=1u<<bit;if(old.ma[i]>=old.ma[j2]&&z.ma[i]<z.ma[j2])z.ma_cross_down|=1u<<bit;}}
 unsigned contiguous=(unsigned)(z.consecutive<n?z.consecutive:n);z.patterns=patterns(s->bars+n-contiguous,contiguous);s->last=z;
}
static int push_mode(tb_indicator_book *b,tb_bar x,uint64_t asof,int trading){
 if(!b||!valid(x)||x.t>asof||x.t<=b->last)return 0;
 if(b->last&&x.t-b->last!=1){for(unsigned f=0;f<TB_FRAMES;f++){if(!trading)b->frame[f].last.consecutive=0;memset(b->bucket+f,0,sizeof(tb_bucket));}}
 b->last=x.t;b->price=x.c;advance(b->frame,x,1,trading);
 for(unsigned f=1;f<TB_FRAMES;f++){unsigned step=tb_frame_minutes[f];uint64_t end=(x.t+step-1)/step*step;tb_bucket *a=b->bucket+f;if(a->bar.t!=end){*a=(tb_bucket){.bar={end,x.o,x.h,x.l,x.c},.first=x.t,.last=x.t,.count=1,.valid=1};}else{a->valid&=x.t-a->last==1;a->last=x.t;a->count++;a->bar.h=fmax(a->bar.h,x.h);a->bar.l=fmin(a->bar.l,x.l);a->bar.c=x.c;}if(x.t==end){if(a->valid&&a->count==step&&a->first==end-step+1)advance(b->frame+f,a->bar,step,trading);memset(a,0,sizeof *a);}}
 return 1;
}
int tb_indicator_push(tb_indicator_book *b,tb_bar x,uint64_t asof){return push_mode(b,x,asof,0);}
int tb_indicator_snapshot(const tb_indicator_book *b,unsigned f,tb_indicators *out){if(!b||!out||f>=TB_FRAMES||!b->last)return 0;const tb_indicators *z=&b->frame[f].last;if(!z->at||z->at!=b->last/tb_frame_minutes[f]*tb_frame_minutes[f]||!z->consecutive)return 0;*out=*z;return 1;}
int tb_calendar_init(tb_calendar_book *b,const tb_open_interval *sessions,size_t n,uint64_t start,uint64_t end,uint64_t calendar_id){
 if(!b||!sessions||!n||!calendar_id||start>=end||end>UINT64_MAX-240)return 0;
 uint64_t prev=start;for(size_t i=0;i<n;i++){if(sessions[i].start<prev||sessions[i].start>=sessions[i].end||sessions[i].end>end)return 0;prev=sessions[i].end;}
 memset(b,0,sizeof *b);b->sessions=sessions;b->n=n;b->coverage_start=start;b->coverage_end=end;b->calendar_id=calendar_id;return 1;
}
int tb_calendar_push(tb_calendar_book *b,tb_bar x,uint64_t asof){
 if(!b||!b->calendar_id||!b->sessions||!b->n||!valid(x)||x.t>asof||x.t<=b->book.last||x.t<=b->coverage_start||x.t>b->coverage_end)return 0;
 size_t lo=0,hi=b->n;while(lo<hi){size_t m=lo+(hi-lo)/2;if(b->sessions[m].end<x.t)lo=m+1;else hi=m;}
 if(lo==b->n||x.t<=b->sessions[lo].start)return 0;
 uint64_t last=b->book.last;unsigned transition=TB_CAL_FIRST;
 if(last){
  uint64_t expected;if(b->index>=b->n)return 0;
  if(last<b->sessions[b->index].end)expected=last+1;
  else{if(b->index+1>=b->n)return 0;expected=b->sessions[b->index+1].start+1;}
  if(x.t<expected)return 0;
  transition=x.t!=expected?TB_CAL_MISSING:x.t-last==1?TB_CAL_CONTIGUOUS:TB_CAL_CLOSURE;
 }
 /* A missing open bar invalidates recursive indicators as well as readiness. */
 if(transition==TB_CAL_MISSING){memset(&b->book,0,sizeof b->book);b->resets++;}
 if(!push_mode(&b->book,x,asof,1))return 0;
 b->index=lo;b->transition=transition;
 if(transition==TB_CAL_CLOSURE)b->closures++;
 b->run_minutes=transition==TB_CAL_CONTIGUOUS?b->run_minutes+1:1;
 return 1;
}
int tb_calendar_snapshot(const tb_calendar_book *b,unsigned f,tb_indicators *out){
 return b&&b->calendar_id&&tb_indicator_snapshot(&b->book,f,out);
}
int tb_calendar_ready(const tb_calendar_book *b,unsigned min){
 if(!b||!b->calendar_id||min<50||b->run_minutes<241)return 0;
 for(unsigned f=0;f<TB_FRAMES;f++){tb_indicators z;if(!tb_calendar_snapshot(b,f,&z)||z.consecutive<min)return 0;}
 return 1;
}
