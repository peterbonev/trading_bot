#include "trading_bot/dse18_evidence.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>

static const unsigned steps[TB_FRAMES]={1,5,15,30,60,240};
static const uint64_t core=(UINT64_C(1)<<TB_R_ATR)|(UINT64_C(1)<<TB_R_MACD)|(UINT64_C(1)<<TB_R_RSI)|(UINT64_C(1)<<TB_R_ROC)|(UINT64_C(1)<<TB_R_ADX)|(UINT64_C(1)<<TB_R_REGIME)|(UINT64_C(1)<<TB_R_DI)|(UINT64_C(1)<<TB_R_VELOCITY)|(UINT64_C(1)<<TB_R_ACCEL)|(UINT64_C(1)<<TB_R_VOL_CHANGE);
static tb_cal_observer observer;
static tb_cal_packet base;

static tb_bar fixture_bar(uint64_t t){
 double c=100.+.001*(double)t+.05*sin(.13*(double)t);
 return (tb_bar){t,c-.004,c+.006,c-.006,c};
}

static void make_base(void){
 tb_open_interval open={0,14400};
 assert(tb_cal_observer_init(&observer,&open,1,0,14400,18));
 for(uint64_t t=1;t<=14400;t++)assert(tb_cal_observer_push(&observer,fixture_bar(t),t));
 assert(tb_cal_observer_packet(&observer,50,&base));
}

static tb_ratio_frame ratio_frame(double age,int normal){
 tb_ratio_frame r={0};
 r.mask=(UINT64_C(1)<<TB_R_AGE)|core;
 r.v[TB_R_AGE]=(double)age;
 r.v[TB_R_ATR]=.01;
 if(normal){
  r.v[TB_R_MACD]=.8;r.v[TB_R_RSI]=.6;r.v[TB_R_ROC]=.02;r.v[TB_R_ADX]=.85;
  r.v[TB_R_REGIME]=1;r.v[TB_R_DI]=1;r.v[TB_R_VELOCITY]=.0005;r.v[TB_R_ACCEL]=0;r.v[TB_R_VOL_CHANGE]=1;
 }else{
  r.v[TB_R_MACD]=.02;r.v[TB_R_RSI]=0;r.v[TB_R_ROC]=.0002;r.v[TB_R_ADX]=.10;
  r.v[TB_R_REGIME]=.05;r.v[TB_R_DI]=-.05;r.v[TB_R_VELOCITY]=-.03;r.v[TB_R_ACCEL]=.02;r.v[TB_R_VOL_CHANGE]=8;
 }
 return r;
}

/* mode: 0 calm, 1 collapse, 2 cross-timeframe contradiction, 3 missing H4 ADX. */
static void packet_at(tb_cal_packet *p,uint64_t origin,unsigned mode){
 *p=base;
 p->ratios.origin=origin;p->ratios.trailing.origin=origin;
 p->run_minutes=origin-p->dependency_start;p->closures=p->resets=p->reopened=p->closed_minutes=0;p->closure_jump_bps=0;
 for(unsigned f=0;f<TB_FRAMES;f++){
  p->count[f]=(origin-p->dependency_start)/steps[f];p->elapsed[f]=steps[f];
  unsigned normal=1;
  if(mode==1)normal=0;
  else if(mode==2)normal=(f&1u);
  p->ratios.frame[f]=ratio_frame((double)(origin%steps[f])/(double)steps[f],(int)normal);
 }
 if(mode==3){p->ratios.frame[5].mask&=~(UINT64_C(1)<<TB_R_ADX);p->ratios.frame[5].v[TB_R_ADX]=0;}
 unsigned char wire[TB_CAL_RATIO_BYTES];assert(tb_cal_pack(p,wire,sizeof wire));
}

static void assert_features_bounded(const tb_dse18_evidence *e){
 for(unsigned i=0;i<TB_DSE18_FEATURES;i++){
  assert(isfinite(e->v[i]));
  if(e->feature_mask&(UINT64_C(1)<<i))assert(e->v[i]>=-1.&&e->v[i]<=1.);
 }
}

static int same_evidence(const tb_dse18_evidence *a,const tb_dse18_evidence *b){
 if(a->origin!=b->origin||a->asof!=b->asof||a->feature_mask!=b->feature_mask||a->frame_valid_mask!=b->frame_valid_mask||a->frame_missing_mask!=b->frame_missing_mask)return 0;
 if(a->state!=b->state||a->evidence_ready!=b->evidence_ready||a->essential_missing!=b->essential_missing||a->stale!=b->stale||a->transient!=b->transient||a->persistent!=b->persistent)return 0;
 if(a->recovery_confirmed!=b->recovery_confirmed||a->closure_break!=b->closure_break||a->missing_open_reset!=b->missing_open_reset||a->unknown_reason!=b->unknown_reason||a->risk_streak!=b->risk_streak||a->calm_streak!=b->calm_streak)return 0;
 return !memcmp(a->v,b->v,sizeof a->v);
}
static int same_tracker(const tb_dse18_tracker *a,const tb_dse18_tracker *b){
 if(a->last_origin!=b->last_origin||a->last_closures!=b->last_closures||a->last_resets!=b->last_resets||a->last_calendar_id!=b->last_calendar_id||a->last_dependency_start!=b->last_dependency_start||a->initialized!=b->initialized||a->used!=b->used||a->next!=b->next||a->risk_streak!=b->risk_streak||a->calm_streak!=b->calm_streak||a->episode_active!=b->episode_active)return 0;
 for(unsigned i=0;i<TB_DSE18_HISTORY;i++)if(a->samples[i].origin!=b->samples[i].origin||a->samples[i].collapse!=b->samples[i].collapse)return 0;
 return 1;
}

typedef struct {tb_dse18_tracker tracker;tb_dse18_evidence evidence[64];} trajectory;
static void run_prefix(trajectory *run,uint64_t start,unsigned n){
 tb_dse18_tracker_init(&run->tracker);
 for(unsigned i=0;i<n;i++){
  tb_cal_packet p;
  packet_at(&p,start+i,0);
  assert(tb_dse18_tracker_update(&run->tracker,&p,start+i,&run->evidence[i]));
  assert_features_bounded(&run->evidence[i]);
 }
}

static void test_state_machine(void){
 tb_dse18_tracker tracker;tb_dse18_evidence e,prior;
 tb_dse18_tracker_init(&tracker);
 for(unsigned i=0;i<40;i++){
  tb_cal_packet p;packet_at(&p,14401+i,0);
  assert(tb_dse18_tracker_update(&tracker,&p,14401+i,&e));assert_features_bounded(&e);
 }
 assert(e.evidence_ready&&!e.essential_missing&&!e.stale&&!e.persistent&&!e.transient&&!e.recovery_confirmed);
 assert(e.state==TB_DSE18_CLEAR&&!e.unknown_reason);
 assert(e.v[TB_DSE18_F_AVAILABILITY]==1&&e.v[TB_DSE18_F_COLLAPSE_MEAN]<.25&&e.v[TB_DSE18_F_CONTRADICTION]<.1);

 /* One brief collapse is explicitly transient and cannot latch the episode. */
 tb_cal_packet p;packet_at(&p,14441,1);assert(tb_dse18_tracker_update(&tracker,&p,14441,&e));assert(e.transient&&!e.persistent&&e.risk_streak==1);
 assert(e.state==TB_DSE18_TRANSIENT_STATE);
 packet_at(&p,14442,0);assert(tb_dse18_tracker_update(&tracker,&p,14442,&e));assert(!e.transient&&!e.persistent&&e.risk_streak==0);

 /* Three corroborated fresh observations are required to confirm persistence. */
 for(unsigned i=0;i<3;i++){
  packet_at(&p,14443+i,1);assert(tb_dse18_tracker_update(&tracker,&p,14443+i,&e));
  if(i<2)assert(e.transient&&!e.persistent);else assert(!e.transient&&e.persistent&&e.risk_streak==3);
 }
 assert(e.state==TB_DSE18_PERSISTENT_STATE&&e.v[TB_DSE18_F_CORROBORATION]>.9&&e.v[TB_DSE18_F_CONTRADICTION]<.1);

 /* Cross-timeframe contradiction invalidates confirmation while maintaining uncertainty. */
 tb_dse18_tracker contrast;tb_dse18_tracker_init(&contrast);
 for(unsigned i=0;i<5;i++){packet_at(&p,14401+i,2);assert(tb_dse18_tracker_update(&contrast,&p,14401+i,&e));assert(!e.persistent);}
 assert(e.state==TB_DSE18_UNKNOWN&&(e.unknown_reason&TB_DSE18_UNKNOWN_CONTRADICTION));
 assert(e.v[TB_DSE18_F_CONTRADICTION]>.7&&e.v[TB_DSE18_F_UNCERTAINTY]>.7&&!e.persistent);

 /* Recovery needs three fresh, non-contradictory calm origins. */
 for(unsigned i=0;i<3;i++){
  packet_at(&p,14446+i,0);assert(tb_dse18_tracker_update(&tracker,&p,14446+i,&e));
  if(i<2){assert(e.persistent&&!e.recovery_confirmed&&e.state==TB_DSE18_RECOVERING);assert(fabs(e.v[TB_DSE18_F_RECOVERY_PROGRESS]-(double)(i+1)/3.)<1e-12);}
  else assert(!e.persistent&&e.recovery_confirmed&&e.state==TB_DSE18_CLEAR&&e.calm_streak==TB_DSE18_RECOVERY_RUNS&&e.v[TB_DSE18_F_CALM_STREAK]==1&&e.v[TB_DSE18_F_RECOVERY_PROGRESS]==1);
 }

 /* Missing and stale evidence cannot recover, and an active episode stays latched. */
 for(unsigned i=0;i<3;i++){packet_at(&p,14449+i,1);assert(tb_dse18_tracker_update(&tracker,&p,14449+i,&e));}
 assert(e.persistent);
 packet_at(&p,14452,3);assert(tb_dse18_tracker_update(&tracker,&p,14452,&e));
 assert(!e.evidence_ready&&e.essential_missing&&e.persistent&&!e.recovery_confirmed&&e.v[TB_DSE18_F_UNCERTAINTY]==1);
 assert(e.state==TB_DSE18_UNKNOWN&&(e.unknown_reason&TB_DSE18_UNKNOWN_ESSENTIAL));
 assert(!(e.feature_mask&(UINT64_C(1)<<TB_DSE18_F_SHORT_MEAN)));
 packet_at(&p,14453,0);assert(tb_dse18_tracker_update(&tracker,&p,14453+5,&e));
 assert(e.stale&&!e.evidence_ready&&e.persistent&&e.v[TB_DSE18_F_STALE_AGE]==5./60.);
 assert(e.state==TB_DSE18_UNKNOWN&&(e.unknown_reason&TB_DSE18_UNKNOWN_STALE));
 for(unsigned i=0;i<3;i++){packet_at(&p,14454+i,0);assert(tb_dse18_tracker_update(&tracker,&p,14454+i,&e));}
 assert(!e.persistent&&e.recovery_confirmed);

 /* Structurally malformed, duplicate and out-of-order packets leave state and output unchanged. */
 prior=e;tb_dse18_tracker saved=tracker;
 packet_at(&p,14454,0);assert(!tb_dse18_tracker_update(&tracker,&p,14454,&e));assert(same_tracker(&saved,&tracker)&&same_evidence(&prior,&e));
 packet_at(&p,14457,0);p.ratios.frame[0].v[TB_R_MACD]=NAN;assert(!tb_dse18_tracker_update(&tracker,&p,14457,&e));assert(same_tracker(&saved,&tracker)&&same_evidence(&prior,&e));
 assert(!tb_dse18_tracker_update(&tracker,&p,14456,&e));assert(!tb_dse18_tracker_update(NULL,&p,14457,&e));
 assert(!tb_dse18_tracker_update(&tracker,NULL,14457,&e));assert(!tb_dse18_tracker_update(&tracker,&p,14457,NULL));
}

static void test_calendar_continuity(void){
 tb_dse18_tracker tracker;tb_dse18_evidence e;tb_cal_packet p;
 tb_dse18_tracker_init(&tracker);
 for(unsigned i=0;i<4;i++){packet_at(&p,14401+i,0);assert(tb_dse18_tracker_update(&tracker,&p,14401+i,&e));}
 assert(e.state==TB_DSE18_CLEAR);

 /* A completed closure record breaks continuity without fabricating recovery. */
 packet_at(&p,20160,0);p.run_minutes=241;p.reopened=19920;p.closed_minutes=100;p.closures=1;
 p.count[0]=241;for(unsigned f=1;f<TB_FRAMES;f++)p.count[f]=50;
 assert(tb_dse18_tracker_update(&tracker,&p,20160,&e));
 assert(e.closure_break&&!e.missing_open_reset&&e.state==TB_DSE18_UNKNOWN&&(e.unknown_reason&TB_DSE18_UNKNOWN_CLOSURE));
 assert(!e.evidence_ready);
 assert(e.v[TB_DSE18_F_CLOSURE_BREAK]==1&&!e.persistent&&!e.recovery_confirmed);

 /* A missing-open reset is separately visible and resets recursive evidence. */
 tb_dse18_tracker_init(&tracker);packet_at(&p,14401,0);assert(tb_dse18_tracker_update(&tracker,&p,14401,&e));
 packet_at(&p,34800,0);p.dependency_start=22800;p.run_minutes=12000;p.resets=1;
 p.count[0]=12000;p.count[5]=50;for(unsigned f=1;f<TB_FRAMES;f++)p.count[f]=(34800-22800)/steps[f];
 assert(tb_dse18_tracker_update(&tracker,&p,34800,&e));
 assert(e.missing_open_reset&&!e.closure_break&&e.state==TB_DSE18_UNKNOWN&&(e.unknown_reason&TB_DSE18_UNKNOWN_MISSING_OPEN));
 assert(!e.evidence_ready);
 assert(e.v[TB_DSE18_F_MISSING_OPEN_RESET]==1);
}

static void valid_closure_packet(tb_cal_packet *p,uint64_t origin,unsigned mode){
 packet_at(p,origin,mode);p->run_minutes=origin-19920u+1u;p->reopened=19920;p->closed_minutes=100;p->closures=1;
 p->count[0]=p->run_minutes;for(unsigned f=1;f<TB_FRAMES;f++)p->count[f]=50;
 unsigned char wire[TB_CAL_RATIO_BYTES];assert(tb_cal_pack(p,wire,sizeof wire));
}

static void test_unknown_cannot_advance(void){
 tb_dse18_tracker tracker;tb_dse18_evidence e;tb_cal_packet p;tb_dse18_tracker_init(&tracker);
 for(unsigned i=0;i<5;i++){packet_at(&p,14401+i,0);assert(tb_dse18_tracker_update(&tracker,&p,14401+i,&e));}
 for(unsigned i=0;i<4;i++){packet_at(&p,14406+i,1);assert(tb_dse18_tracker_update(&tracker,&p,14406+i,&e));}
 assert(e.persistent);
 packet_at(&p,14410,2);assert(tb_dse18_tracker_update(&tracker,&p,14410,&e));
 assert(e.persistent&&e.calm_streak==0&&e.risk_streak==0&&e.state==TB_DSE18_UNKNOWN&&(e.unknown_reason&TB_DSE18_UNKNOWN_CONTRADICTION));
 assert(!(e.feature_mask&(UINT64_C(1)<<TB_DSE18_F_SHORT_MEAN)));
 valid_closure_packet(&p,20160,0);assert(tb_dse18_tracker_update(&tracker,&p,20160,&e));
 assert(e.persistent&&!e.recovery_confirmed&&e.calm_streak==0&&e.v[TB_DSE18_F_RECOVERY_PROGRESS]==0);
 assert(e.state==TB_DSE18_UNKNOWN&&(e.unknown_reason&TB_DSE18_UNKNOWN_CLOSURE));
}

static void test_counter_integrity(void){
 tb_dse18_tracker tracker;tb_dse18_evidence e,prior;tb_cal_packet p;tb_dse18_tracker_init(&tracker);
 for(unsigned i=0;i<2;i++){packet_at(&p,14401+i,0);assert(tb_dse18_tracker_update(&tracker,&p,14401+i,&e));}
 prior=e;
 packet_at(&p,14403,0);p.calendar_id=19;assert(!tb_dse18_tracker_update(&tracker,&p,14403,&e));assert(same_evidence(&prior,&e));
 packet_at(&p,14403,0);p.closures=1;assert(!tb_dse18_tracker_update(&tracker,&p,14403,&e));assert(same_evidence(&prior,&e));
 packet_at(&p,14403,0);p.dependency_start=1;p.run_minutes=14402;
 for(unsigned f=0;f<TB_FRAMES;f++){uint64_t at=p.ratios.origin/steps[f]*steps[f];p.count[f]=(at-p.dependency_start)/steps[f];}
 unsigned char wire[TB_CAL_RATIO_BYTES];assert(tb_cal_pack(&p,wire,sizeof wire));assert(!tb_dse18_tracker_update(&tracker,&p,14403,&e));assert(same_evidence(&prior,&e));

 tb_dse18_tracker second;tb_dse18_tracker_init(&second);
 valid_closure_packet(&p,20160,0);assert(tb_dse18_tracker_update(&second,&p,20160,&e));
 prior=e;packet_at(&p,20161,0);assert(!tb_dse18_tracker_update(&second,&p,20161,&e));assert(same_evidence(&prior,&e));
}

static void test_risk_saturation(void){
 tb_dse18_tracker tracker;tb_dse18_evidence e;tb_cal_packet p;tb_dse18_tracker_init(&tracker);
 for(unsigned i=0;i<70;i++){packet_at(&p,14401+i,1);assert(tb_dse18_tracker_update(&tracker,&p,14401+i,&e));assert_features_bounded(&e);}
 assert(e.persistent&&e.risk_streak==TB_DSE18_HISTORY&&e.v[TB_DSE18_F_RISK_STREAK]==1);
}

static void test_observer_closure_stream(void){
 tb_cal_observer live;tb_dse18_tracker tracker;tb_dse18_evidence e;tb_cal_packet p;
 tb_open_interval sessions[]={{0,12000},{13000,25000}};assert(tb_cal_observer_init(&live,sessions,2,0,25000,29));
 for(uint64_t t=1;t<=12000;t++)assert(tb_cal_observer_push(&live,fixture_bar(t),t));
 assert(tb_cal_observer_packet(&live,50,&p));tb_dse18_tracker_init(&tracker);assert(tb_dse18_tracker_update(&tracker,&p,12000,&e)&&e.state==TB_DSE18_CLEAR);
 for(uint64_t t=13001;t<=13440;t++)assert(tb_cal_observer_push(&live,fixture_bar(t),t));
 assert(tb_cal_observer_packet(&live,50,&p));assert(tb_dse18_tracker_update(&tracker,&p,13440,&e));
 assert(e.closure_break&&e.state==TB_DSE18_UNKNOWN&&(e.unknown_reason&TB_DSE18_UNKNOWN_CLOSURE)&&e.v[TB_DSE18_F_CLOSURE_BREAK]==1);
 assert(!e.evidence_ready);
}

static void test_causality_and_observability(void){
 /* Identical observed prefixes must produce identical evidence even when the future differs. */
 trajectory a,b;run_prefix(&a,14401,4);run_prefix(&b,14401,4);
 for(unsigned i=0;i<4;i++)assert(same_evidence(&a.evidence[i],&b.evidence[i]));
 for(unsigned i=0;i<6;i++){
  tb_cal_packet p;packet_at(&p,14405+i,i<3?0:1);
  assert(tb_dse18_tracker_update(&a.tracker,&p,14405+i,&a.evidence[4+i]));
  packet_at(&p,14405+i,0);assert(tb_dse18_tracker_update(&b.tracker,&p,14405+i,&b.evidence[4+i]));
 }
 assert(!same_evidence(&a.evidence[9],&b.evidence[9]));

 /* Non-core pattern bits are not DSE.18 observables and cannot alter features. */
 tb_dse18_tracker x,y;tb_dse18_evidence ex,ey;tb_dse18_tracker_init(&x);tb_dse18_tracker_init(&y);
 tb_cal_packet p,q;packet_at(&p,14401,0);q=p;
 q.ratios.frame[0].mask|=UINT64_C(1)<<TB_R_PATTERN;q.ratios.frame[0].v[TB_R_PATTERN]=1;
 assert(tb_dse18_tracker_update(&x,&p,14401,&ex)&&tb_dse18_tracker_update(&y,&q,14401,&ey));
 assert(same_evidence(&ex,&ey));
}

static void test_panel(void){
 tb_dse18_panel p;
 double calm[]={.05,.08,.06,.07,.09,.05,.04,.08,.06,.07};
 unsigned char all[]={1,1,1,1,1,1,1,1,1,1};
 assert(tb_dse18_panel_evaluate(calm,all,10,&p)&&p.available==10&&p.mean<.1&&p.contradiction<.1&&p.uncertainty<.1);
 double split[]={.95,.90,.95,.05,.05,.10,.05,.95,.90,.05};
 assert(tb_dse18_panel_evaluate(split,all,10,&p)&&p.contradiction>.7&&p.uncertainty>.7&&p.corroboration<.2);
 unsigned char missing[]={1,0,0,0,0,0,0,0,0,0};
 assert(tb_dse18_panel_evaluate(calm,missing,10,&p)&&p.available==1&&p.uncertainty>=.9&&p.corroboration<=.1);
 double bad[]={NAN,0};unsigned char one[]={1,1};
 assert(!tb_dse18_panel_evaluate(bad,one,2,&p)&&p.n==0);
 unsigned char invalid[]={2};assert(!tb_dse18_panel_evaluate(calm,invalid,1,&p)&&p.n==0);
 assert(!tb_dse18_panel_evaluate(calm,all,0,&p)&&!tb_dse18_panel_evaluate(calm,all,TB_DSE18_PANEL_MAX+1,&p));
}

int main(void){
 make_base();test_state_machine();test_calendar_continuity();test_unknown_cannot_advance();test_counter_integrity();test_risk_saturation();test_observer_closure_stream();test_causality_and_observability();test_panel();
 puts("DSE.18 evidence PASS: causal persistence, cross-timeframe contradiction, stale/missing uncertainty, controlled recovery, panel disagreement");return 0;
}
