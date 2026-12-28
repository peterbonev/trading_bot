/* Offline research tool: replays completed M1 bars through the native calendar
 * observer and writes the deterministic ratio frames. No order authority.
 * Input as corpus18_extract. Output (binary, host order): one record per
 * stride-aligned origin that has a valid packet. */
#include "trading_bot/calendar_observation.h"
#include <stdio.h>
#include <stdlib.h>
#include <inttypes.h>

typedef struct {uint64_t origin,mask[TB_FRAMES];double v[TB_FRAMES][TB_RATIO_WIDTH];} record;
_Static_assert(sizeof(record)==8+8*TB_FRAMES+8*TB_FRAMES*TB_RATIO_WIDTH,"record layout");

static tb_cal_observer observer;

int main(void){
 uint64_t id,stride;size_t n;
 if(scanf("%"SCNu64" %"SCNu64" %zu",&id,&stride,&n)!=3||!stride||!n||n>100000)return 2;
 tb_open_interval *s=malloc(n*sizeof *s);if(!s)return 2;
 for(size_t i=0;i<n;i++)if(scanf("%"SCNu64" %"SCNu64,&s[i].start,&s[i].end)!=2)return 2;
 if(!tb_cal_observer_init(&observer,s,n,s[0].start,s[n-1].end,id))return 3;
 tb_bar b;int got;
 while((got=scanf("%"SCNu64" %lf %lf %lf %lf",&b.t,&b.o,&b.h,&b.l,&b.c))==5){
  if(!tb_cal_observer_push(&observer,b,b.t)){fprintf(stderr,"rejected bar %"PRIu64"\n",b.t);return 4;}
  tb_cal_packet p;if(b.t%stride||!tb_cal_observer_packet(&observer,50,&p))continue;
  record r={.origin=p.ratios.origin};
  for(unsigned f=0;f<TB_FRAMES;f++){r.mask[f]=p.ratios.frame[f].mask;for(unsigned i=0;i<TB_RATIO_WIDTH;i++)r.v[f][i]=p.ratios.frame[f].v[i];}
  if(fwrite(&r,sizeof r,1,stdout)!=1)return 6;
 }
 free(s);
 return got==EOF?0:2;
}
