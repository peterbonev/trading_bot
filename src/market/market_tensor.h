#ifndef A4_MARKET_TENSOR_H
#define A4_MARKET_TENSOR_H
#include <math.h>
#include <stdint.h>
#include <stddef.h>
#define A4T_FRAMES 5
#define A4T_SLOTS 60
#define A4T_FEATURES 6
/* Causal market observation contract v1. UTC close timestamps in epoch minutes. */
static const unsigned a4t_minutes[5]={1,5,15,30,60};
typedef struct {uint64_t t;double o,h,l,c;} a4t_bar;
typedef struct {uint64_t origin;double v[5][60][6];unsigned char mask[5][60];} a4t_tensor;
static inline int a4t_bar_ok(a4t_bar b){return b.t&&isfinite(b.o)&&isfinite(b.h)&&isfinite(b.l)&&isfinite(b.c)&&b.l>0&&b.l<=fmin(b.o,b.c)&&b.h>=fmax(b.o,b.c);}
/* Exactly one complete UTC-aligned H1 window plus its preceding M1 close. */
static inline int a4t_build(const a4t_bar b[61],a4t_tensor *out){
 if(!b||!out||b[60].t%60)return 0;
 for(int i=0;i<61;i++)if(!a4t_bar_ok(b[i])||(i&&(b[i].t<=b[i-1].t||b[i].t-b[i-1].t!=1)))return 0;
 a4t_tensor z={0};z.origin=b[60].t;
 for(int f=0;f<5;f++){unsigned d=a4t_minutes[f];for(unsigned j=0;j<60/d;j++){
  unsigned a=1+j*d,e=a+d-1;double hi=b[a].h,lo=b[a].l,rv=0;
  for(unsigned k=a;k<=e;k++){hi=fmax(hi,b[k].h);lo=fmin(lo,b[k].l);double r=10000*(log(b[k].c)-log(b[k-1].c));rv+=r*r;}
  double o=log(b[a].o),c=log(b[e].c),h=log(hi),l=log(lo);double *v=z.v[f][j];
  v[0]=10000*(c-log(b[a-1].c));v[1]=10000*(c-o);v[2]=10000*(h-l);v[3]=10000*(h-fmax(o,c));v[4]=10000*(fmin(o,c)-l);v[5]=rv/d;
  for(int k=0;k<6;k++)if(!isfinite(v[k]))return 0;
  z.mask[f][j]=1;
 }}*out=z;return 1;
}
#endif
