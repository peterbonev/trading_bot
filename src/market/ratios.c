#include "trading_bot/ratios.h"
#include <math.h>
#include <string.h>
static int pos(double x){return isfinite(x)&&x>0;}
static void value(tb_ratio_frame *f,unsigned i,double x){if(isfinite(x)){f->v[i]=x==0?0:x;f->mask|=UINT64_C(1)<<i;}}
static void divv(tb_ratio_frame *f,unsigned i,double x,double d){if(pos(d))value(f,i,x/d);}
static int bar_ok(tb_bar b){return pos(b.l)&&pos(b.o)&&pos(b.c)&&pos(b.h)&&b.l<=fmin(b.o,b.c)&&b.h>=fmax(b.o,b.c);}
int tb_ratio_encode(const tb_indicator_book *b,const tb_observation *t,unsigned min,tb_ratio_packet *out){
 if(!out)return 0;
 memset(out,0,sizeof *out);
 if(!b||!t||!b->last||!pos(b->price)||min<50||t->origin!=b->last||t->version!=2||t->window!=240||t->n!=1902)return 0;
 for(unsigned i=0;i<t->n;i++)if(!isfinite(t->v[i])||(i%6>=2&&t->v[i]<0))return 0;
 const unsigned step[6]={1,5,15,30,60,240},period[4]={25,50,100,200};
 tb_ratio_packet z={.origin=b->last,.version=TB_RATIO_VERSION,.trailing=*t};
 for(unsigned j=0;j<TB_FRAMES;j++){
  const tb_frame_state *s=b->frame+j;const tb_indicators *a=&s->last;tb_ratio_frame *f=z.frame+j;
  if(!a->at||a->at!=b->last/step[j]*step[j]||!s->used||s->used>TB_HISTORY||a->consecutive<min||a->consecutive>a->count||!pos(a->close)||s->bars[s->used-1].t!=a->at||s->bars[s->used-1].c!=a->close)return 0;
  unsigned n=s->used;tb_bar c=s->bars[n-1];if(!bar_ok(c))return 0;
  value(f,TB_R_AGE,(double)(b->last-a->at)/step[j]);divv(f,TB_R_CURRENT,b->price-a->close,a->atr);if(pos(a->atr))divv(f,TB_R_ATR,a->atr,a->close);
  if(isfinite(a->bb_sd)&&a->bb_sd>=0&&pos(a->bb_mean)){divv(f,TB_R_BB_WIDTH,a->bb_sd,a->bb_mean);divv(f,TB_R_BB_Z,a->close-a->bb_mean,a->bb_sd);}
  if(pos(a->lower)&&pos(a->upper)&&a->lower<=a->upper){divv(f,TB_R_BB_LOW,a->close-a->lower,a->atr);divv(f,TB_R_BB_HIGH,a->close-a->upper,a->atr);}
  divv(f,TB_R_MACD,a->macd,a->atr);if(a->rsi>=0&&a->rsi<=100)value(f,TB_R_RSI,(a->rsi-50)/50);value(f,TB_R_ROC,a->roc/100);if(a->adx>=0&&a->adx<=100)value(f,TB_R_ADX,a->adx/100);
  if(a->regime>=-1&&a->regime<=1)value(f,TB_R_REGIME,a->regime);
  if(a->di>=-1&&a->di<=1&&isfinite(a->adx))value(f,TB_R_DI,a->di);
  divv(f,TB_R_MOMENTUM,a->momentum[0],a->atr);value(f,TB_R_MOMENTUM+1,a->momentum[1]/100);value(f,TB_R_MOMENTUM+2,a->momentum[2]/100);
  if(a->pivot_valid==1)for(unsigned i=0;i<7;i++)if(pos(a->pivot[i]))divv(f,TB_R_PIVOT+i,a->close-a->pivot[i],a->atr);
  unsigned ma=0;for(unsigned i=0;i<4;i++)if((a->ma_mask&(1u<<i))&&a->consecutive>=period[i]&&n>=period[i]&&pos(a->ma[i])){ma|=1u<<i;value(f,TB_R_MA+i,a->close/a->ma[i]-1);}
  unsigned bit=0;for(unsigned i=0;i<4;i++)for(unsigned k=i+1;k<4;k++,bit++)if((ma&((1u<<i)|(1u<<k)))==((1u<<i)|(1u<<k))){value(f,TB_R_MA_PAIR+bit,a->ma[i]/a->ma[k]-1);if(a->consecutive>period[k]){unsigned up=(a->ma_cross_up>>bit)&1,down=(a->ma_cross_down>>bit)&1;if(!(up&&down))value(f,TB_R_CROSS+bit,(int)up-(int)down);}}
  if(n>=5)for(unsigned i=0;i<9;i++)value(f,TB_R_PATTERN+i,(a->patterns>>i)&1);
  double range=c.h-c.l;divv(f,TB_R_BODY,c.c-c.o,range);divv(f,TB_R_UPPER,c.h-fmax(c.o,c.c),range);divv(f,TB_R_LOWER,fmin(c.o,c.c)-c.l,range);divv(f,TB_R_RANGE,range,c.c);
  /* Local log-return velocity, acceleration and two five-return RMS windows.
   * Only completed candles, same cadence; no extrapolated future movement. */
  double r[10];unsigned m=0;while(m<10&&m+1<n&&m+1<a->consecutive){tb_bar x=s->bars[n-1-m],y=s->bars[n-2-m];if(!bar_ok(x)||!bar_ok(y)||x.t<=y.t||x.t-y.t!=step[j])break;r[m++]=log(x.c/y.c);}
  if(m>=1)value(f,TB_R_VELOCITY,r[0]);
  if(m>=2)value(f,TB_R_ACCEL,r[0]-r[1]);
  if(m==10){double u=0,v=0;for(unsigned i=0;i<5;i++){u+=r[i]*r[i];v+=r[i+5]*r[i+5];}divv(f,TB_R_VOL_CHANGE,sqrt(u),sqrt(v));}
 }
 *out=z;return 1;
}
