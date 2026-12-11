#include "trading_bot/ratios.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>
static tb_indicator_book books[2];static tb_observation trail;static tb_ratio_packet a,b;
static void fixture(tb_indicator_book *book,double scale){
 const unsigned step[6]={1,5,15,30,60,240};book->last=50001;book->price=101*scale;
 for(unsigned j=0;j<6;j++){tb_frame_state *s=book->frame+j;tb_indicators *x=&s->last;uint64_t at=book->last/step[j]*step[j];s->used=200;for(unsigned i=0;i<200;i++){double c=90+.05*i;s->bars[i]=(tb_bar){at-(199-i)*step[j],(c-.02)*scale,(c+.1)*scale,(c-.1)*scale,c*scale};}
  *x=(tb_indicators){.at=at,.count=200,.consecutive=200,.regime=1,.di=1,.pivot_valid=1,.ma_mask=15,.patterns=2,.ma_cross_up=1,.close=s->bars[199].c,.macd=.2*scale,.rsi=60,.roc=2,.adx=30,.atr=.3*scale,.bb_mean=99*scale,.bb_sd=.5*scale,.lower=98*scale,.upper=100*scale,.momentum={.02*scale,2,1}};
  for(unsigned i=0;i<7;i++)x->pivot[i]=(98+.4*i)*scale;
  for(unsigned i=0;i<4;i++)x->ma[i]=(99-.5*i)*scale;
 }
}
int main(void){
 fixture(books,1);fixture(books+1,1000);trail=(tb_observation){.origin=50001,.version=2,.window=240,.n=1902};for(unsigned i=0;i<1902;i++)trail.v[i]=(double)(i%6);
 assert(tb_ratio_encode(books,&trail,50,&a)&&tb_ratio_encode(books+1,&trail,50,&b));unsigned valid=0;double max=0;
 for(unsigned j=0;j<6;j++){assert(a.frame[j].mask==b.frame[j].mask);for(unsigned i=0;i<TB_RATIO_WIDTH;i++){double d=fabs(a.frame[j].v[i]-b.frame[j].v[i]);assert(d<1e-10);max=fmax(max,d);valid+=(unsigned)((a.frame[j].mask>>i)&1);}}
 assert(valid==312); /* 3 unavailable crosses/frame: MA200 requires 201 observations. */
 assert(a.frame[5].v[TB_R_REGIME]==1&&a.frame[5].v[TB_R_AGE]==(double)(50001%240)/240);
 books[1].frame[5].last.regime=-1;assert(tb_ratio_encode(books+1,&trail,50,&b)&&b.frame[5].v[TB_R_REGIME]==-1);
 books[0].frame[0].last.atr=0;books[0].frame[0].last.bb_sd=0;assert(tb_ratio_encode(books,&trail,50,&b));assert(!(b.frame[0].mask&(UINT64_C(1)<<TB_R_MACD))&&!(b.frame[0].mask&(UINT64_C(1)<<TB_R_BB_Z))&&b.frame[0].v[TB_R_MACD]==0);
 books[0].frame[0].last.at--;assert(!tb_ratio_encode(books,&trail,50,&b)&&b.version==0);books[0].frame[0].last.at++;
 trail.origin++;assert(!tb_ratio_encode(books,&trail,50,&b));trail.origin--;trail.v[2]=-1;assert(!tb_ratio_encode(books,&trail,50,&b));trail.v[2]=2;trail.v[3]=NAN;assert(!tb_ratio_encode(books,&trail,50,&b));trail.v[3]=3;
 books[0].frame[5].last.consecutive=49;assert(!tb_ratio_encode(books,&trail,50,&b));
 printf("A169A.2 PASS: %u valid ratios, 1000x scale invariance max delta %.3g; H4 separation, mask, timestamp, warmup guards\n",valid,max);return 0;
}
