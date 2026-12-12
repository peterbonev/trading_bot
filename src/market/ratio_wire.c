#include "trading_bot/ratio_wire.h"
#include <float.h>
#include <math.h>
#include <string.h>
_Static_assert(sizeof(double)==8 && DBL_MANT_DIG==53 && DBL_MAX_EXP==1024,"binary64 required");
_Static_assert(TB_FRAMES==6 && TB_RATIO_WIDTH==55 && TB_OBS_FEATURES==1902,"version mismatch");
static void put(unsigned char *p,uint64_t x){for(unsigned i=0;i<8;i++)p[i]=(unsigned char)(x>>(8*i));}
static uint64_t get(const unsigned char *p){uint64_t x=0;for(unsigned i=0;i<8;i++)x|=(uint64_t)p[i]<<(8*i);return x;}
static void putd(unsigned char *p,double d){uint64_t x;d=d==0?0:d;memcpy(&x,&d,8);put(p,x);}
static double getd(const unsigned char *p){uint64_t x=get(p);double d;memcpy(&d,&x,8);return d;}
static int valid(const tb_ratio_packet *p){
 if(!p||!p->origin||p->version!=TB_RATIO_VERSION||p->trailing.origin!=p->origin||p->trailing.version!=2||p->trailing.window!=240||p->trailing.n!=1902)return 0;
 const unsigned step[6]={1,5,15,30,60,240};
 for(unsigned f=0;f<6;f++){
  const tb_ratio_frame *r=p->frame+f;
  if(r->mask>>55||!(r->mask&1)||r->v[0]!=(double)(p->origin%step[f])/step[f])return 0;
  for(unsigned i=0;i<55;i++)if(!isfinite(r->v[i])||(!(r->mask&(UINT64_C(1)<<i))&&r->v[i]!=0))return 0;
 }
 for(unsigned i=0;i<1902;i++)if(!isfinite(p->trailing.v[i])||(i%6>=2&&p->trailing.v[i]<0))return 0;
 return 1;
}
int tb_ratio_pack(const tb_ratio_packet *p,unsigned char *out,size_t n){
 if(!out||n!=TB_RATIO_WIRE_BYTES||!valid(p))return 0;
 memcpy(out,"TBRATIO1",8);put(out+8,p->origin);put(out+16,1);put(out+24,6);put(out+32,55);put(out+40,1902);
 unsigned char *q=out+48;for(unsigned f=0;f<6;f++){put(q,p->frame[f].mask);q+=8;for(unsigned i=0;i<55;i++,q+=8)putd(q,p->frame[f].v[i]);}
 for(unsigned i=0;i<1902;i++,q+=8)putd(q,p->trailing.v[i]);
 return 1;
}
int tb_ratio_unpack(const unsigned char *in,size_t n,tb_ratio_packet *out){
 if(!in||!out||n!=TB_RATIO_WIRE_BYTES||memcmp(in,"TBRATIO1",8)||get(in+16)!=1||get(in+24)!=6||get(in+32)!=55||get(in+40)!=1902)return 0;
 tb_ratio_packet z={.origin=get(in+8),.version=1};z.trailing.origin=z.origin;z.trailing.version=2;z.trailing.window=240;z.trailing.n=1902;
 const unsigned char *q=in+48;for(unsigned f=0;f<6;f++){z.frame[f].mask=get(q);q+=8;for(unsigned i=0;i<55;i++,q+=8){if(get(q)==(UINT64_C(1)<<63))return 0;z.frame[f].v[i]=getd(q);}}
 for(unsigned i=0;i<1902;i++,q+=8){if(get(q)==(UINT64_C(1)<<63))return 0;z.trailing.v[i]=getd(q);}
 if(!valid(&z))return 0;
 *out=z;return 1;
}
