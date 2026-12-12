#include "trading_bot/behavior_discrepancy.h"
#include <math.h>
static double residual(double x,tb_mb_interval p){return x<p.low?x-p.low:x>p.high?x-p.high:0;}
int tb_mb_compare(const tb_mb_benchmark *b,const tb_mb_observation *o,uint64_t last_origin,tb_mb_discrepancy *out){
 if(!b||!o||!out||!tb_mb_matches(b,o->node_id,o->position_id,o->revision,o->source_id,o->instrument_id,b->binding.opened_ms,b->binding.deadline_ms,(unsigned)b->binding.side,b->binding.entry))return TB_MB_INVALID;
 const tb_mb_forecast *f=&b->forecast;
 if(o->origin<=f->origin||o->origin<=last_origin||o->origin>UINT64_MAX/60000||o->observed_ms/60000!=o->origin||o->observed_ms<b->binding.opened_ms||o->observed_ms>b->binding.deadline_ms||o->ratio_version!=f->ratio_version||o->calendar_id!=f->calendar_id||!isfinite(o->price)||o->price<=0)return TB_MB_INVALID;
 for(unsigned j=0;j<TB_MB_FRAMES;j++){
  if(o->mask[j]>>TB_MB_WIDTH)return TB_MB_INVALID;
  for(unsigned i=0;i<TB_MB_WIDTH;i++)if((o->mask[j]>>i)&1){if(!isfinite(o->ratio[j][i]))return TB_MB_INVALID;}else if(o->ratio[j][i]!=0)return TB_MB_INVALID;
 }
 if(o->wall_minutes!=o->origin-f->origin||o->trading_minutes>o->wall_minutes||o->closures||o->trading_minutes!=o->wall_minutes)return TB_MB_CLOCK_HOLD;
 unsigned k=0;
 for(;k<TB_MB_KNOTS;k++)if(f->knot[k].trading_minutes==o->trading_minutes&&f->knot[k].wall_minutes==o->wall_minutes)break;
 if(k==TB_MB_KNOTS)return TB_MB_NOT_DUE;
 const tb_mb_knot *p=&f->knot[k];
 tb_mb_discrepancy z={.node_id=o->node_id,.position_id=o->position_id,.revision=o->revision,.origin=o->origin,.observed_ms=o->observed_ms,.capture_id=f->capture_id,.knot=k,.status=TB_MB_COMPARED};
 z.price_bps=10000*(log(o->price)-log(f->reference));z.price_delta=residual(z.price_bps,p->price);z.price_mid_delta=z.price_bps-p->price.mid;
 if(!isfinite(z.price_delta)||!isfinite(z.price_mid_delta))return TB_MB_INVALID;
 for(unsigned j=0;j<TB_MB_FRAMES;j++){
  z.matched[j]=o->mask[j]&p->mask[j];z.missing[j]=p->mask[j]&~o->mask[j];
  if(z.missing[j])z.status=TB_MB_PARTIAL;
  for(unsigned i=0;i<TB_MB_WIDTH;i++)if((z.matched[j]>>i)&1){
   double d=residual(o->ratio[j][i],p->ratio[j][i]);if(!isfinite(d))return TB_MB_INVALID;
   z.ratio_delta[j][i]=d;z.count[j]++;z.outside[j]+=d!=0;
  }
 }
 *out=z;return (int)z.status;
}
