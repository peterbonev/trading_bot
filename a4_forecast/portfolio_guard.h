#ifndef A4_PORTFOLIO_GUARD_H
#define A4_PORTFOLIO_GUARD_H
#include "shadow_bridge.h"
/* Offline/shadow reference only. Broker adapter supplies reconciled account
 * amounts, pending reservations, contract conversion and session deadline. */
typedef struct {double equity,free_margin,used_margin,reserved_margin,open_risk,reserved_risk;double used_by_inst[4],reserved_by_inst[4];uint64_t asof,session_end;unsigned reconciled,halted;} a4p_account;
typedef struct {double total_margin_fraction,total_risk_fraction,trade_risk_fraction,score[4];uint64_t score_asof;} a4p_policy;
typedef struct {double multiplier,leverage,min_qty,step,fee_bps,slip_bps;} a4p_contract;
typedef struct {double qty,margin,risk,entry,stop,target;uint64_t deadline;unsigned shadow_only;} a4p_order;
static inline int a4p_nonneg(double x){return isfinite(x)&&x>=0;}
/* Continuous positive score weights with equal baseline; scores must be based
 * on prior realized account-currency returns, never unrealized/future gains. */
static inline int a4p_weights(const a4p_policy *p,double w[4]){double sum=0;for(unsigned i=0;i<4;i++){if(!isfinite(p->score[i]))return 0;w[i]=1+fmax(0,fmin(p->score[i],3));sum+=w[i];}for(unsigned i=0;i<4;i++)w[i]/=sum;return 1;}
static inline int a4p_size(const a4p_account *a,const a4p_policy *p,const a4p_contract *c,a4n_key k,const a4b_plan *plan,uint64_t now,a4p_order *out){
 if(!a||!p||!c||!plan||!out||a->reconciled!=1||a->halted||a->asof!=now||!now||a->session_end<=now||!a4n_key_ok(k)||(k.instrument<2&&k.regime!=2)||a->session_end-now<k.horizon||plan->origin!=now||plan->shadow_only!=1||plan->direction!=(k.side?-1:1))return 0;
 if(!a4b_pos(a->equity)||!a4p_nonneg(a->free_margin)||!a4p_nonneg(a->used_margin)||!a4p_nonneg(a->reserved_margin)||!a4p_nonneg(a->open_risk)||!a4p_nonneg(a->reserved_risk)||!a4b_pos(p->total_margin_fraction)||p->total_margin_fraction>.35||!a4b_pos(p->total_risk_fraction)||p->total_risk_fraction>(k.regime==0?.05:k.regime==1?.10:.15)||!a4b_pos(p->trade_risk_fraction)||p->trade_risk_fraction>p->total_risk_fraction||!p->score_asof||p->score_asof>=now)return 0;
 if(!a4b_pos(c->multiplier)||!a4b_pos(c->leverage)||c->leverage<1||c->leverage>(k.instrument<2?20:100)||!a4b_pos(c->min_qty)||!a4b_pos(c->step)||!a4p_nonneg(c->fee_bps)||!a4p_nonneg(c->slip_bps))return 0;
 double used=0,reserved=0,w[4];if(!a4p_weights(p,w))return 0;for(unsigned i=0;i<4;i++){if(!a4p_nonneg(a->used_by_inst[i])||!a4p_nonneg(a->reserved_by_inst[i]))return 0;used+=a->used_by_inst[i];reserved+=a->reserved_by_inst[i];}
 if(fabs(used-a->used_margin)>1e-9*fmax(1,a->equity)||fabs(reserved-a->reserved_margin)>1e-9*fmax(1,a->equity))return 0;
 int d=plan->direction;if(!a4b_pos(plan->entry)||!a4b_pos(plan->stop)||!a4b_pos(plan->target)||d*(plan->entry-plan->stop)<=0||d*(plan->target-plan->entry)<=0)return 0;
 double cap=a->equity*p->total_margin_fraction,margin=fmin(a->free_margin-a->reserved_margin,fmin(cap-a->used_margin-a->reserved_margin,cap*w[k.instrument]-a->used_by_inst[k.instrument]-a->reserved_by_inst[k.instrument]));
 double risk=fmin(a->equity*p->trade_risk_fraction,a->equity*p->total_risk_fraction-a->open_risk-a->reserved_risk),cost=plan->entry*(c->fee_bps+c->slip_bps)/10000;
 double unit_m=plan->entry*c->multiplier/c->leverage,unit_r=(d*(plan->entry-plan->stop)+cost)*c->multiplier;
 if(!a4b_pos(margin)||!a4b_pos(risk)||!a4b_pos(unit_m)||!a4b_pos(unit_r)||d*(plan->target-plan->entry)<=cost)return 0;
 double qty=floor(fmin(margin/unit_m,risk/unit_r)/c->step)*c->step;if(!a4b_pos(qty)||qty<c->min_qty||qty*unit_m>margin||qty*unit_r>risk)return 0;
 *out=(a4p_order){qty,qty*unit_m,qty*unit_r,plan->entry,plan->stop,plan->target,now+k.horizon,1};return 1;
}
typedef struct {int direction;double stop,target;uint64_t deadline;unsigned protected_ack;} a4p_position;
enum {A4P_KEEP=0,A4P_CLOSE=1,A4P_UPDATE_PAIR=2};
/* Independent exit monitor: never requires NN/HF-X admission. */
static inline int a4p_monitor(const a4p_position *p,uint64_t now,unsigned halted,double bid,double ask,double lower,double upper){
 if(!p||p->protected_ack!=1||halted||!now||now>=p->deadline||!a4b_pos(bid)||!a4b_pos(ask)||ask<bid||!a4b_pos(p->stop)||!a4b_pos(p->target)||!a4b_pos(lower)||!a4b_pos(upper)||lower>=upper)return A4P_CLOSE;
 if(p->direction==1)return p->stop>=p->target||bid<=p->stop||bid>=p->target||bid<=lower?A4P_CLOSE:A4P_KEEP;
 if(p->direction==-1)return p->stop<=p->target||ask>=p->stop||ask<=p->target||ask>=upper?A4P_CLOSE:A4P_KEEP;return A4P_CLOSE;
}
/* Trailing SL may tighten only in a paired TP extension; no risk expansion.
 * Broker must acknowledge both modifications atomically or close/reconcile. */
static inline int a4p_pair(const a4p_position *p,double bid,double ask,double stop,double target,unsigned trend){
 if(!p||p->protected_ack!=1||trend!=1||!a4b_pos(bid)||!a4b_pos(ask)||ask<bid||!a4b_pos(stop)||!a4b_pos(target)||!a4b_pos(p->stop)||!a4b_pos(p->target))return A4P_KEEP;
 int d=p->direction;if(d!=1&&d!=-1)return A4P_KEEP;double x=d==1?bid:ask;if(d*(x-stop)<=0||d*(target-x)<=0||d*(stop-p->stop)<0||d*(target-p->target)<=0)return A4P_KEEP;return A4P_UPDATE_PAIR;
}
#endif
