#include "trading_bot/behavior_forecast.h"
#include <math.h>
#include <string.h>
_Static_assert(TB_FRAMES==TB_MB_FRAMES&&TB_RATIO_WIDTH==TB_MB_WIDTH,"ratio ABI");
static const unsigned knots[4]={5,15,30,60};
static int pos(double x){return isfinite(x)&&x>0;}
static int categorical(unsigned i){return i==TB_R_REGIME||i==TB_R_DI||(i>=TB_R_CROSS&&i<TB_R_BODY);}
static int packet_ok(const tb_cal_packet *r){
 unsigned char wire[TB_CAL_RATIO_BYTES];if(!tb_cal_pack(r,wire,sizeof wire))return 0;
 for(unsigned f=0;f<TB_FRAMES;f++)for(unsigned i=0;i<TB_RATIO_WIDTH;i++)if(categorical(i)&&((r->ratios.frame[f].mask>>i)&1)){
  double v=r->ratios.frame[f].v[i];if(v!=0&&v!=1&&(v!=-1||i>=TB_R_PATTERN))return 0;
 }
 return 1;
}
static void calendar(const tb_cal_packet *r,double x[18]){
 x[0]=(double)(r->ratios.origin-r->dependency_start);x[1]=(double)r->run_minutes;x[2]=r->reopened?1:0;x[3]=r->reopened?(double)(r->ratios.origin-r->reopened):0;x[4]=(double)r->closed_minutes;x[5]=r->closure_jump_bps;
 for(unsigned i=0;i<6;i++){x[6+i]=(double)r->count[i];x[12+i]=(double)r->elapsed[i];}
}
static int continuous(const tb_cal_packet *a,const tb_cal_packet *b,unsigned h){
 return packet_ok(b)&&b->ratios.origin==a->ratios.origin+h&&b->calendar_id==a->calendar_id&&b->dependency_start==a->dependency_start&&b->closures==a->closures&&b->resets==a->resets&&b->reopened==a->reopened&&b->closed_minutes==a->closed_minutes&&b->closure_jump_bps==a->closure_jump_bps&&b->run_minutes>=a->run_minutes&&b->run_minutes-a->run_minutes==h&&b->count[0]>=a->count[0]&&b->count[0]-a->count[0]==h;
}
static double distance(const tb_cal_packet *a,const tb_cal_packet *b,const tb_mb_analogue_policy *p){
 double d=0;
 for(unsigned j=0;j<TB_FRAMES;j++){
  const tb_ratio_frame *x=&a->ratios.frame[j],*y=&b->ratios.frame[j];
  if(x->mask!=y->mask||x->v[0]!=y->v[0])return INFINITY;
  for(unsigned i=1;i<TB_RATIO_WIDTH;i++)if((x->mask>>i)&1){
   if(categorical(i)&&x->v[i]!=y->v[i])return INFINITY;
   d=fmax(d,fabs(x->v[i]-y->v[i])/p->ratio_scale[i]);
  }
 }
 for(unsigned i=0;i<TB_OBS_FEATURES;i++)d=fmax(d,fabs(a->ratios.trailing.v[i]-b->ratios.trailing.v[i])/p->trailing_scale[i%6]);
 double x[18],y[18];calendar(a,x);calendar(b,y);
 if(x[2]!=y[2])return INFINITY;
 for(unsigned i=0;i<18;i++)d=fmax(d,fabs(x[i]-y[i])/p->calendar_scale[i]);
 return d;
}
static tb_mb_interval interval(double v[TB_MB_ANALOGUE_MAX],unsigned n){
 for(unsigned i=1;i<n;i++){double x=v[i];unsigned j=i;while(j&&v[j-1]>x){v[j]=v[j-1];j--;}v[j]=x;}
 return (tb_mb_interval){v[(10*n+99)/100-1],v[(50*n+99)/100-1],v[(90*n+99)/100-1]};
}
int tb_mb_forecast_analogues(const tb_mb_forecast_query *q,const tb_mb_analogue *library,size_t n,const tb_mb_analogue_policy *p,tb_mb_forecast *out,tb_mb_analogue_trace *trace){
 if(!q||!p||!out||!trace||(!library&&n)||!q->capture_id||!q->source_id||!q->instrument_id||!q->generation||!q->fit_end||!pos(q->reference)||!packet_ok(q->entry)||!pos(p->max_distance)||p->neighbors<3||p->neighbors>TB_MB_ANALOGUE_MAX)return TB_MB_FORECAST_INVALID;
 uint64_t t=q->entry->ratios.origin;unsigned h=0,digest=0;
 for(unsigned i=0;i<4;i++)if(q->horizon==knots[i])h=i+1;
 for(unsigned i=0;i<32;i++)digest|=q->entry_digest[i];
 if(!h||!digest||q->fit_end>=t||t>UINT64_MAX/60000-60||q->created_ms/60000!=t||q->session_end<t+q->horizon)return TB_MB_FORECAST_INVALID;
 for(unsigned i=0;i<TB_MB_WIDTH;i++)if(!pos(p->ratio_scale[i]))return TB_MB_FORECAST_INVALID;
 for(unsigned i=0;i<6;i++)if(!pos(p->trailing_scale[i]))return TB_MB_FORECAST_INVALID;
 for(unsigned i=0;i<18;i++)if(!pos(p->calendar_scale[i]))return TB_MB_FORECAST_INVALID;
 for(unsigned j=0;j<6;j++)if(!p->required[j]||(p->required[j]&1)||p->required[j]>>TB_MB_WIDTH||(q->entry->ratios.frame[j].mask&p->required[j])!=p->required[j])return TB_MB_FORECAST_INVALID;
 const tb_mb_analogue *top[TB_MB_ANALOGUE_MAX];tb_mb_analogue_trace z={0};uint64_t last=0;
 for(size_t i=0;i<n;i++){
  const tb_mb_analogue *a=library+i;
  if(a->source_id!=q->source_id||a->instrument_id!=q->instrument_id||!pos(a->reference)||!packet_ok(a->entry)||a->entry->calendar_id!=q->entry->calendar_id)return TB_MB_FORECAST_INVALID;
  uint64_t origin=a->entry->ratios.origin;
  if(origin<=last||origin>q->fit_end||q->horizon>q->fit_end-origin||a->session_end<origin+q->horizon)return TB_MB_FORECAST_INVALID;
  last=origin;
  for(unsigned k=0;k<h;k++)if(!pos(a->price[k])||!continuous(a->entry,a->future[k],knots[k]))return TB_MB_FORECAST_INVALID;
  double d=distance(q->entry,a->entry,p);
  if(!isfinite(d)||d>p->max_distance)continue;
  unsigned j=0;while(j<z.count&&z.distance[j]<=d)j++;
  if(j==p->neighbors)continue;
  if(z.count<p->neighbors)z.count++;
  for(unsigned k=z.count-1;k>j;k--){top[k]=top[k-1];z.origin[k]=z.origin[k-1];z.distance[k]=z.distance[k-1];}
  top[j]=a;z.origin[j]=origin;z.distance[j]=d;
 }
 if(z.count!=p->neighbors)return TB_MB_FORECAST_HOLD;
 tb_mb_forecast f={.capture_id=q->capture_id,.source_id=q->source_id,.instrument_id=q->instrument_id,.generation=q->generation,.fit_end=q->fit_end,.origin=t,.created_ms=q->created_ms,.horizon=q->horizon,.ratio_version=TB_CAL_RATIO_VERSION,.calendar_id=q->entry->calendar_id,.reference=q->reference};
 memcpy(f.entry_digest,q->entry_digest,32);
 for(unsigned k=0;k<h;k++){
  tb_mb_knot *x=&f.knot[k];x->trading_minutes=x->wall_minutes=knots[k];double v[TB_MB_ANALOGUE_MAX];
  for(unsigned i=0;i<z.count;i++)v[i]=10000*(log(top[i]->price[k])-log(top[i]->reference));
  x->price=interval(v,z.count);
  for(unsigned j=0;j<6;j++){
   uint64_t mask=((UINT64_C(1)<<TB_MB_WIDTH)-1)&~UINT64_C(1);
   for(unsigned i=0;i<z.count;i++)mask&=top[i]->future[k]->ratios.frame[j].mask;
   if((mask&p->required[j])!=p->required[j])return TB_MB_FORECAST_HOLD;
   x->mask[j]=mask;
   for(unsigned a=1;a<TB_MB_WIDTH;a++)if((mask>>a)&1){
    for(unsigned i=0;i<z.count;i++)v[i]=top[i]->future[k]->ratios.frame[j].v[a];
    x->ratio[j][a]=interval(v,z.count);
   }
  }
 }
 if(!tb_mb_forecast_valid(&f))return TB_MB_FORECAST_INVALID;
 *out=f;*trace=z;return TB_MB_FORECAST_READY;
}
