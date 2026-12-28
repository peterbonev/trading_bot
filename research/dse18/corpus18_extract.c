/* Offline research tool: replays completed M1 bars through the native calendar
 * observer and DSE.18 tracker. No order authority.
 * Input (text): calendar_id stride n_sessions, then n_sessions "start end"
 * pairs, then "t o h l c" rows. Output (binary, host order): one record per
 * stride-aligned origin that has a valid packet. */
#include "trading_bot/dse18_evidence.h"
#include <stdio.h>
#include <stdlib.h>
#include <inttypes.h>

typedef struct {uint64_t origin,feature_mask;uint32_t state,ready,unknown_reason,pad;double v[TB_DSE18_FEATURES];} record;
_Static_assert(sizeof(record)==32+8*TB_DSE18_FEATURES,"record layout");

static tb_cal_observer observer;
static tb_dse18_tracker tracker;

int main(void){
 uint64_t id,stride;size_t n;
 if(scanf("%"SCNu64" %"SCNu64" %zu",&id,&stride,&n)!=3||!stride||!n||n>100000)return 2;
 tb_open_interval *s=malloc(n*sizeof *s);if(!s)return 2;
 for(size_t i=0;i<n;i++)if(scanf("%"SCNu64" %"SCNu64,&s[i].start,&s[i].end)!=2)return 2;
 if(!tb_cal_observer_init(&observer,s,n,s[0].start,s[n-1].end,id))return 3;
 tb_dse18_tracker_init(&tracker);
 tb_bar b;int got;
 while((got=scanf("%"SCNu64" %lf %lf %lf %lf",&b.t,&b.o,&b.h,&b.l,&b.c))==5){
  if(!tb_cal_observer_push(&observer,b,b.t)){fprintf(stderr,"rejected bar %"PRIu64"\n",b.t);return 4;}
  tb_cal_packet p;if(!tb_cal_observer_packet(&observer,50,&p))continue;
  tb_dse18_evidence e;if(!tb_dse18_tracker_update(&tracker,&p,b.t,&e)){fprintf(stderr,"tracker rejected %"PRIu64"\n",b.t);return 5;}
  if(b.t%stride)continue;
  record r={e.origin,e.feature_mask,(uint32_t)e.state,e.evidence_ready,e.unknown_reason,0,{0}};
  for(unsigned i=0;i<TB_DSE18_FEATURES;i++)r.v[i]=e.v[i];
  if(fwrite(&r,sizeof r,1,stdout)!=1)return 6;
 }
 free(s);
 return got==EOF?0:2;
}
