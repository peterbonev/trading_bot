#include "trading_bot/ratio_wire.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>
static tb_ratio_packet a,b;static unsigned char raw[TB_RATIO_WIRE_BYTES],copy[TB_RATIO_WIRE_BYTES];
int main(void){
 const unsigned step[6]={1,5,15,30,60,240};a.origin=50001;a.version=1;a.trailing.origin=a.origin;a.trailing.version=2;a.trailing.window=240;a.trailing.n=1902;
 for(unsigned f=0;f<6;f++){a.frame[f].mask=(UINT64_C(1)<<55)-1;a.frame[f].v[0]=(double)(a.origin%step[f])/step[f];for(unsigned i=1;i<55;i++)a.frame[f].v[i]=(int)i-20.5;}
 a.frame[0].mask&=~(UINT64_C(1)<<4);a.frame[0].v[4]=-0.;for(unsigned i=0;i<1902;i++)a.trailing.v[i]=i%6==0?-1.25:(double)i/8;
 assert(tb_ratio_pack(&a,raw,sizeof raw)&&tb_ratio_unpack(raw,sizeof raw,&b)&&tb_ratio_pack(&b,copy,sizeof copy)&&!memcmp(raw,copy,sizeof raw));assert(b.origin==a.origin&&!signbit(b.frame[0].v[4])&&b.frame[5].mask==a.frame[5].mask&&b.trailing.v[1901]==a.trailing.v[1901]);
 for(size_t n=0;n<sizeof raw;n++)assert(!tb_ratio_unpack(raw,n,&b));assert(b.origin==a.origin);
 memcpy(copy,raw,sizeof raw);copy[16]=2;assert(!tb_ratio_unpack(copy,sizeof copy,&b));memcpy(copy,raw,sizeof raw);copy[54]|=128;assert(!tb_ratio_unpack(copy,sizeof copy,&b));memcpy(copy,raw,sizeof raw);copy[56+4*8+7]=128;assert(!tb_ratio_unpack(copy,sizeof copy,&b));memcpy(copy,raw,sizeof raw);copy[56+4*8]=1;assert(!tb_ratio_unpack(copy,sizeof copy,&b));
 a.frame[0].v[4]=1;assert(!tb_ratio_pack(&a,copy,sizeof copy));a.frame[0].v[4]=0;a.trailing.v[2]=-1;assert(!tb_ratio_pack(&a,copy,sizeof copy));a.trailing.v[2]=NAN;assert(!tb_ratio_pack(&a,copy,sizeof copy));a.trailing.v[2]=1;a.trailing.origin++;assert(!tb_ratio_pack(&a,copy,sizeof copy));
 printf("ratio wire PASS: %u bytes, 2232 values, 6 masks, %u truncations, canonical roundtrip\n",(unsigned)sizeof raw,(unsigned)sizeof raw);return 0;
}
