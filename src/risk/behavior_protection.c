#include "trading_bot/behavior_protection.h"
#include <math.h>
static int pos(double x){return isfinite(x)&&x>0;}
static double grid(double x,double tick,int up){double n=x/tick;if(!pos(n)||n>0x1p52)return NAN;return (up?ceil(n):floor(n))*tick;}
int tb_mb_protect(const tb_mb_benchmark *b,const tb_mb_observation *o,uint64_t last_origin,const tb_mb_live *l,const tb_mb_policy *p,tb_mb_intent *out){
 if(!b||!o||!l||!p||!out||!p->max_quote_age_ms||!p->max_state_age_ms||!p->ttl_ms||!pos(p->adverse_bps)||!pos(p->emergency_bps)||p->emergency_bps<=p->adverse_bps||!pos(p->sl_fraction)||p->sl_fraction>=1||!pos(p->tp_fraction)||p->tp_fraction>=1||!pos(p->max_spread_bps)||!p->min_deviating_frames||p->min_deviating_frames>6)return 0;
 if(l->revision!=o->revision||l->now_ms<o->observed_ms||l->now_ms/60000!=o->origin||l->now_ms>=b->binding.deadline_ms||l->quote_ms<o->observed_ms||l->quote_ms>l->now_ms||l->state_ms>l->now_ms||l->state_ms<b->binding.opened_ms||l->quote_ms<b->binding.opened_ms||l->now_ms-l->quote_ms>=p->max_quote_age_ms||l->now_ms-l->state_ms>=p->max_state_age_ms||l->acknowledged!=1||!pos(l->bid)||!pos(l->ask)||l->ask<l->bid||!pos(l->sl)||!pos(l->tp)||!pos(l->tick)||!isfinite(l->min_distance)||l->min_distance<0)return 0;
 tb_mb_discrepancy z;
 int status=tb_mb_compare(b,o,last_origin,&z);
 if(status==TB_MB_INVALID)return 0;
 int d=b->binding.side==1?1:-1;double x=d==1?l->bid:l->ask;
 double spread=10000*(log(l->ask)-log(l->bid));
 if(!isfinite(spread)||spread>p->max_spread_bps||d*(x-l->sl)<=0||d*(l->tp-x)<=0||d*(l->sl-b->binding.sl)<0)return 0;
 tb_mb_intent a={.position_id=b->binding.position_id,.revision=l->revision,.capture_id=b->forecast.capture_id,.origin=o->origin,.asof_ms=l->now_ms,.quote_ms=l->quote_ms,.shadow_only=1,.evidence_status=(unsigned)status,.sl=l->sl,.tp=l->tp};
 if(status!=TB_MB_COMPARED){*out=a;return 1;}
 unsigned frames=0;for(unsigned i=0;i<6;i++)frames+=z.outside[i]!=0;
 double adverse=-d*z.price_delta;
 if(adverse<p->adverse_bps){*out=a;return 1;}
 double sl=grid(x-d*fmax(l->min_distance,d*(x-l->sl)*p->sl_fraction),l->tick,d<0);
 double tp=grid(x+d*fmax(l->min_distance,d*(l->tp-x)*p->tp_fraction),l->tick,d>0);
 int s=pos(sl)&&d*(sl-l->sl)>0&&d*(x-sl)>0&&d*(x-sl)>=l->min_distance;
 int t=pos(tp)&&d*(l->tp-tp)>0&&d*(tp-x)>0&&d*(tp-x)>=l->min_distance;
 if(t&&s&&frames>=p->min_deviating_frames){a.action=TB_MB_TIGHTEN_PAIR;a.sl=sl;a.tp=tp;}
 else if(adverse>=p->emergency_bps&&s){a.action=TB_MB_EMERGENCY_SL;a.sl=sl;}
 else if(t&&frames>=p->min_deviating_frames){a.action=TB_MB_REDUCE_TP;a.tp=tp;}
 if(a.action){
  uint64_t ttl=p->ttl_ms,q=p->max_quote_age_ms-(l->now_ms-l->quote_ms)-1,v=p->max_state_age_ms-(l->now_ms-l->state_ms)-1,m=59999-l->now_ms%60000,e=b->binding.deadline_ms-l->now_ms-1;
  if(ttl>q)ttl=q;
  if(ttl>v)ttl=v;
  if(ttl>m)ttl=m;
  if(ttl>e)ttl=e;
  if(!ttl){a.action=TB_MB_KEEP;a.sl=l->sl;a.tp=l->tp;}else a.valid_until_ms=l->now_ms+ttl;
 }
 *out=a;return 1;
}
