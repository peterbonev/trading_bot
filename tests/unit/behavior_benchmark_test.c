#include "trading_bot/behavior_benchmark.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>
static tb_mb_forecast f;
static tb_mb_benchmark b,q;
static unsigned char bytes[TB_MB_BYTES],again[TB_MB_BYTES];
static tb_mb_binding v={17,18,1,60000020,63600000,1,100,98,105};
static void setup(void){
 memset(&f,0,sizeof f);f.capture_id=1;f.source_id=2;f.instrument_id=3;f.generation=4;f.fit_end=999;f.origin=1000;f.created_ms=60000010;f.horizon=60;f.ratio_version=2;f.calendar_id=5;f.entry_digest[0]=1;f.reference=100;
 const unsigned h[]={5,15,30,60};for(unsigned k=0;k<4;k++){tb_mb_knot *z=&f.knot[k];z->trading_minutes=z->wall_minutes=h[k];z->price=(tb_mb_interval){-20,5,30};for(unsigned j=0;j<6;j++){z->mask[j]=UINT64_C(1)<<7;z->ratio[j][7]=(tb_mb_interval){-.1,0,.1};}}
}
int main(void){
 setup();assert(tb_mb_seal(&f,&v,&b));assert(tb_mb_pack(&b,bytes,sizeof bytes));assert(tb_mb_unpack(bytes,sizeof bytes,&q));assert(tb_mb_pack(&q,again,sizeof again)&&!memcmp(bytes,again,sizeof bytes));
 assert(tb_mb_matches(&q,17,18,2,2,3,v.opened_ms,v.deadline_ms,1,100));assert(!tb_mb_matches(&q,17,18,0,2,3,v.opened_ms,v.deadline_ms,1,100));assert(!tb_mb_matches(&q,19,18,2,2,3,v.opened_ms,v.deadline_ms,1,100));assert(!tb_mb_matches(&q,17,18,2,2,4,v.opened_ms,v.deadline_ms,1,100));assert(!tb_mb_matches(&q,17,18,2,2,3,v.opened_ms,v.deadline_ms+1,1,100));
 for(size_t n=0;n<sizeof bytes;n++)assert(!tb_mb_unpack(bytes,n,&q));
 memcpy(again,bytes,sizeof bytes);again[0]='X';assert(!tb_mb_unpack(again,sizeof again,&q));memcpy(again,bytes,sizeof bytes);memset(again+120,0,8);again[127]=0x80;assert(!tb_mb_unpack(again,sizeof again,&q));assert(tb_mb_pack(&q,again,sizeof again)&&!memcmp(bytes,again,sizeof bytes));
 f.knot[0].ratio[0][7].low=NAN;assert(!tb_mb_seal(&f,&v,&q));setup();f.knot[0].mask[0]|=1;assert(!tb_mb_seal(&f,&v,&q));setup();f.knot[0].mask[0]=0;assert(!tb_mb_seal(&f,&v,&q));setup();f.knot[0].ratio[0][8].mid=1;assert(!tb_mb_seal(&f,&v,&q));setup();f.knot[0].wall_minutes++;assert(!tb_mb_seal(&f,&v,&q));setup();f.fit_end=f.origin;assert(!tb_mb_seal(&f,&v,&q));setup();f.calendar_id=0;assert(!tb_mb_seal(&f,&v,&q));f.ratio_version=1;assert(tb_mb_seal(&f,&v,&q));
 setup();tb_mb_binding bad=v;bad.opened_ms=f.created_ms-1;assert(!tb_mb_seal(&f,&bad,&q));bad=v;bad.deadline_ms++;bad.deadline_ms+=100;assert(!tb_mb_seal(&f,&bad,&q));bad=v;bad.side=2;assert(!tb_mb_seal(&f,&bad,&q));bad.sl=105;bad.tp=98;assert(tb_mb_seal(&f,&bad,&q));
 f.horizon=5;memset(f.knot+1,0,3*sizeof f.knot[0]);bad=v;bad.deadline_ms=60300000;assert(tb_mb_seal(&f,&bad,&q));f.knot[1].price.mid=1;assert(!tb_mb_seal(&f,&bad,&q));
 puts("behavior benchmark PASS: canonical roundtrip, truncations, identity, causal binding, masks, horizon and side");return 0;
}
