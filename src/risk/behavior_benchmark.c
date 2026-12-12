#include "trading_bot/behavior_benchmark.h"
#include <float.h>
#include <math.h>
#include <string.h>
_Static_assert(sizeof(double)==8 && DBL_MANT_DIG==53 && DBL_MAX_EXP==1024,"binary64 required");
static const unsigned knots[4]={5,15,30,60};
static int pos(double x){return isfinite(x)&&x>0;}
static int interval(tb_mb_interval x,int active){
 if(!active)return x.low==0&&x.mid==0&&x.high==0;
 return isfinite(x.low)&&isfinite(x.mid)&&isfinite(x.high)&&x.low<=x.mid&&x.mid<=x.high;
}
int tb_mb_forecast_valid(const tb_mb_forecast *f){
 if(!f||!f->capture_id||!f->source_id||!f->instrument_id||!f->generation||!f->fit_end||f->fit_end>=f->origin||f->origin>UINT64_MAX/60000-60||f->created_ms/60000!=f->origin||!pos(f->reference))return 0;
 if(!((f->ratio_version==1&&!f->calendar_id)||(f->ratio_version==2&&f->calendar_id)))return 0;
 unsigned digest=0,h=0;for(unsigned i=0;i<32;i++)digest|=f->entry_digest[i];
 for(unsigned i=0;i<4;i++)if(f->horizon==knots[i])h=i+1;
 if(!digest||!h)return 0;
 for(unsigned k=0;k<4;k++){
  const tb_mb_knot *z=&f->knot[k];int a=k<h;
  /* Intraday initial ABI: no scheduled closure within a forecast horizon. */
  if(z->trading_minutes!=(a?knots[k]:0)||z->wall_minutes!=z->trading_minutes||!interval(z->price,a))return 0;
  for(unsigned j=0;j<TB_MB_FRAMES;j++){
   uint64_t m=z->mask[j];if((a&&(!m||(m&1)||m>>TB_MB_WIDTH))||(!a&&m))return 0;
   for(unsigned i=0;i<TB_MB_WIDTH;i++)if(!interval(z->ratio[j][i],(int)((m>>i)&1)))return 0;
  }
 }
 return 1;
}
static int binding(const tb_mb_forecast *f,const tb_mb_binding *b){
 if(!b||!b->node_id||!b->position_id||!b->initial_revision||b->opened_ms<f->created_ms||b->opened_ms>=(f->origin+5)*60000||b->deadline_ms<(f->origin+f->horizon)*60000||b->deadline_ms-b->opened_ms>f->horizon*60000||!pos(b->entry)||!pos(b->sl)||!pos(b->tp))return 0;
 return (b->side==1&&b->sl<b->entry&&b->entry<b->tp)||(b->side==2&&b->tp<b->entry&&b->entry<b->sl);
}
int tb_mb_seal(const tb_mb_forecast *f,const tb_mb_binding *b,tb_mb_benchmark *out){
 if(!out||!tb_mb_forecast_valid(f)||!binding(f,b))return 0;
 tb_mb_benchmark z={.forecast=*f,.binding=*b};*out=z;return 1;
}
static void put(unsigned char **p,uint64_t x){for(unsigned i=0;i<8;i++)(*p)[i]=(unsigned char)(x>>(8*i));*p+=8;}
static uint64_t get(const unsigned char **p){uint64_t x=0;for(unsigned i=0;i<8;i++)x|=(uint64_t)(*p)[i]<<(8*i);*p+=8;return x;}
static void pd(unsigned char **p,double x){uint64_t u;x=x==0?0:x;memcpy(&u,&x,8);put(p,u);}
static double gd(const unsigned char **p,int *ok){uint64_t u=get(p);double x;memcpy(&x,&u,8);if(u==(UINT64_C(1)<<63))*ok=0;return x;}
static void pi(unsigned char **p,tb_mb_interval x){pd(p,x.low);pd(p,x.mid);pd(p,x.high);}
static tb_mb_interval gi(const unsigned char **p,int *ok){tb_mb_interval x;x.low=gd(p,ok);x.mid=gd(p,ok);x.high=gd(p,ok);return x;}
int tb_mb_pack(const tb_mb_benchmark *b,unsigned char *out,size_t n){
 if(!b||!out||n!=TB_MB_BYTES||!tb_mb_forecast_valid(&b->forecast)||!binding(&b->forecast,&b->binding))return 0;
 const tb_mb_forecast *f=&b->forecast;const tb_mb_binding *v=&b->binding;
 memcpy(out,"TBMBEN01",8);unsigned char *p=out+8;
 const uint64_t a[]={f->capture_id,f->source_id,f->instrument_id,f->generation,f->fit_end,f->origin,f->created_ms,f->horizon,f->ratio_version,f->calendar_id};for(unsigned i=0;i<10;i++)put(&p,a[i]);
 memcpy(p,f->entry_digest,32);p+=32;pd(&p,f->reference);
 const uint64_t c[]={v->node_id,v->position_id,v->initial_revision,v->opened_ms,v->deadline_ms,v->side};for(unsigned i=0;i<6;i++)put(&p,c[i]);pd(&p,v->entry);pd(&p,v->sl);pd(&p,v->tp);
 for(unsigned k=0;k<4;k++){const tb_mb_knot *z=&f->knot[k];put(&p,z->trading_minutes);put(&p,z->wall_minutes);for(unsigned j=0;j<6;j++)put(&p,z->mask[j]);pi(&p,z->price);for(unsigned j=0;j<6;j++)for(unsigned i=0;i<55;i++)pi(&p,z->ratio[j][i]);}
 return (size_t)(p-out)==n;
}
int tb_mb_unpack(const unsigned char *in,size_t n,tb_mb_benchmark *out){
 if(!in||!out||n!=TB_MB_BYTES||memcmp(in,"TBMBEN01",8))return 0;
 tb_mb_benchmark z={0};tb_mb_forecast *f=&z.forecast;tb_mb_binding *v=&z.binding;const unsigned char *p=in+8;int ok=1;
 uint64_t *a[]={&f->capture_id,&f->source_id,&f->instrument_id,&f->generation,&f->fit_end,&f->origin,&f->created_ms,&f->horizon,&f->ratio_version,&f->calendar_id};for(unsigned i=0;i<10;i++)*a[i]=get(&p);
 memcpy(f->entry_digest,p,32);p+=32;f->reference=gd(&p,&ok);
 uint64_t *c[]={&v->node_id,&v->position_id,&v->initial_revision,&v->opened_ms,&v->deadline_ms,&v->side};for(unsigned i=0;i<6;i++)*c[i]=get(&p);v->entry=gd(&p,&ok);v->sl=gd(&p,&ok);v->tp=gd(&p,&ok);
 for(unsigned k=0;k<4;k++){tb_mb_knot *x=&f->knot[k];x->trading_minutes=get(&p);x->wall_minutes=get(&p);for(unsigned j=0;j<6;j++)x->mask[j]=get(&p);x->price=gi(&p,&ok);for(unsigned j=0;j<6;j++)for(unsigned i=0;i<55;i++)x->ratio[j][i]=gi(&p,&ok);}
 if(!ok||(size_t)(p-in)!=n||!tb_mb_forecast_valid(f)||!binding(f,v))return 0;
 *out=z;return 1;
}
int tb_mb_matches(const tb_mb_benchmark *b,uint64_t node,uint64_t position,uint64_t revision,uint64_t source,uint64_t instrument,uint64_t opened,uint64_t deadline,unsigned side,double entry){
 return b&&tb_mb_forecast_valid(&b->forecast)&&binding(&b->forecast,&b->binding)&&b->binding.node_id==node&&b->binding.position_id==position&&revision>=b->binding.initial_revision&&b->forecast.source_id==source&&b->forecast.instrument_id==instrument&&b->binding.opened_ms==opened&&b->binding.deadline_ms==deadline&&b->binding.side==side&&b->binding.entry==entry;
}
