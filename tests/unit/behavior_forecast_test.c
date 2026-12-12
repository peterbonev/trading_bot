#include "trading_bot/behavior_forecast.h"
#include <assert.h>
#include <math.h>
#include <string.h>
static tb_cal_packet query,entries[4],future[4][4];
static void packet(tb_cal_packet *p,uint64_t t,uint64_t dep,double x){
 const unsigned steps[]={1,5,15,30,60,240};*p=(tb_cal_packet){0};
 p->ratios.origin=p->ratios.trailing.origin=t;p->ratios.version=2;p->ratios.trailing.version=2;p->ratios.trailing.window=240;p->ratios.trailing.n=1902;p->calendar_id=7;p->dependency_start=dep;p->run_minutes=t-dep;
 for(unsigned j=0;j<6;j++){p->ratios.frame[j].mask=3;p->ratios.frame[j].v[0]=(double)(t%steps[j])/steps[j];p->ratios.frame[j].v[1]=x;p->count[j]=(t/steps[j]*steps[j]-dep)/steps[j];p->elapsed[j]=steps[j];}
}
int main(void){
 const unsigned steps[]={5,15,30,60};tb_mb_analogue a[4];packet(&query,52080,37680,1);
 for(unsigned i=0;i<4;i++){
  uint64_t t=50400+240*i;packet(entries+i,t,t-14400,i==3?5:1);
  a[i]=(tb_mb_analogue){.source_id=1,.instrument_id=2,.session_end=t+60,.entry=entries+i,.reference=100};
  for(unsigned k=0;k<4;k++){packet(&future[i][k],t+steps[k],t-14400,2+i+k);a[i].future[k]=&future[i][k];a[i].price[k]=100.1+i*.1+k*.1;}
 }
 tb_mb_forecast_query q={.capture_id=3,.source_id=1,.instrument_id=2,.generation=1,.fit_end=51200,.created_ms=52080*UINT64_C(60000),.horizon=60,.session_end=52140,.entry_digest={1},.entry=&query,.reference=200};
 tb_mb_analogue_policy p={.max_distance=1,.neighbors=3};
 for(unsigned i=0;i<6;i++){p.required[i]=2;p.trailing_scale[i]=1;}
 for(unsigned i=0;i<55;i++)p.ratio_scale[i]=1;
 for(unsigned i=0;i<18;i++)p.calendar_scale[i]=1;
 tb_mb_forecast f;tb_mb_analogue_trace z;
 assert(tb_mb_forecast_analogues(&q,a,4,&p,&f,&z)==TB_MB_FORECAST_READY);
 assert(z.count==3&&z.origin[0]==50400&&z.origin[2]==50880&&z.distance[0]==0&&f.reference==200&&f.knot[3].ratio[5][1].low==5&&f.knot[3].ratio[5][1].mid==6&&f.knot[3].ratio[5][1].high==7);
 assert(fabs(f.knot[0].price.mid-10000*(log(100.2)-log(100)))<1e-10);
 tb_mb_forecast saved=f;tb_mb_analogue_trace old=z;
 assert(tb_mb_forecast_analogues(&q,a,2,&p,&f,&z)==TB_MB_FORECAST_HOLD&&!memcmp(&saved,&f,sizeof f)&&!memcmp(&old,&z,sizeof z));
 future[1][0].ratios.frame[0].mask=1;future[1][0].ratios.frame[0].v[1]=0;
 assert(tb_mb_forecast_analogues(&q,a,4,&p,&f,&z)==TB_MB_FORECAST_HOLD);future[1][0].ratios.frame[0].mask=3;future[1][0].ratios.frame[0].v[1]=3;
 q.fit_end=51150;assert(tb_mb_forecast_analogues(&q,a,4,&p,&f,&z)==TB_MB_FORECAST_INVALID);q.fit_end=51200;
 future[1][0].resets=1;assert(tb_mb_forecast_analogues(&q,a,4,&p,&f,&z)==TB_MB_FORECAST_INVALID);future[1][0].resets=0;
 q.session_end=52139;assert(tb_mb_forecast_analogues(&q,a,4,&p,&f,&z)==TB_MB_FORECAST_INVALID);q.session_end=52140;
 a[2].source_id=7;assert(tb_mb_forecast_analogues(&q,a,4,&p,&f,&z)==TB_MB_FORECAST_INVALID);
 return 0;
}
