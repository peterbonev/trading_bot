#include "trading_bot/dse18_evidence.h"
#include <math.h>
#include <string.h>

static const unsigned frame_weights[TB_FRAMES]={1,1,1,1,2,2};
static const unsigned total_weight=8;

static double clamp(double x,double lo,double hi){return fmax(lo,fmin(hi,x));}
static double unit(double x){return clamp(x,0.,1.);}
static uint64_t bit(unsigned i){return UINT64_C(1)<<i;}
static uint64_t core_mask(void){
 return bit(TB_R_ATR)|bit(TB_R_MACD)|bit(TB_R_RSI)|bit(TB_R_ROC)|bit(TB_R_ADX)|bit(TB_R_REGIME)|bit(TB_R_DI)|bit(TB_R_VELOCITY)|bit(TB_R_ACCEL)|bit(TB_R_VOL_CHANGE);
}
static void feature(tb_dse18_evidence *e,unsigned i,double x){
 if(i<TB_DSE18_FEATURES&&isfinite(x)){x=x==0?0:x;e->v[i]=x;e->feature_mask|=bit(i);}
}
static void clear_ring(tb_dse18_tracker *t){
 t->used=t->next=t->risk_streak=0;
 t->calm_streak=0;
}
static void append(tb_dse18_tracker *t,uint64_t origin,double collapse){
 t->samples[t->next]=(tb_dse18_sample){.origin=origin,.collapse=collapse};
 t->next=(t->next+1u)%TB_DSE18_HISTORY;
 if(t->used<TB_DSE18_HISTORY)t->used++;
}
static double window_mean(const tb_dse18_tracker *t,unsigned window){
 unsigned n=t->used<TB_DSE18_HISTORY?t->used:TB_DSE18_HISTORY;
 if(window>n)window=n;
 if(!window)return 0.;
 double sum=0.;
 for(unsigned i=0;i<window;i++){
  unsigned at=(t->next+TB_DSE18_HISTORY-1u-i)%TB_DSE18_HISTORY;
  sum+=t->samples[at].collapse;
 }
 return sum/(double)window;
}

static int frame_state(const tb_ratio_frame *f,double *collapse,double *coherence,double *direction,double *instability){
 const uint64_t need=core_mask();
 if((f->mask&need)!=need)return 0;
 double atr=f->v[TB_R_ATR],macd=f->v[TB_R_MACD],rsi=f->v[TB_R_RSI],roc=f->v[TB_R_ROC],adx=f->v[TB_R_ADX];
 double regime=f->v[TB_R_REGIME],di=f->v[TB_R_DI],velocity=f->v[TB_R_VELOCITY];
 double accel=f->v[TB_R_ACCEL],vol_change=f->v[TB_R_VOL_CHANGE],age=f->v[TB_R_AGE];
 if(!isfinite(atr)||atr<=0||!isfinite(vol_change)||vol_change<=0||!isfinite(age)||age<0||age>=1)return 0;
 if(!isfinite(macd)||!isfinite(rsi)||rsi< -1||rsi>1||!isfinite(roc)||!isfinite(adx)||adx<0||adx>1)return 0;
 if(!isfinite(regime)||regime< -1||regime>1||!isfinite(di)||di< -1||di>1||!isfinite(velocity)||!isfinite(accel))return 0;
 double m=tanh(4.*macd),r=tanh(20.*roc),sum=m+r+di+regime+rsi;
 double magnitude=fabs(m)+fabs(r)+fabs(di)+fabs(regime)+fabs(rsi);
 double presence=1.-exp(-magnitude);
 double consensus=magnitude>1e-12?fabs(sum)/magnitude:0.;
 double agreement=consensus*presence;
 *coherence=unit(.35*adx+.65*agreement);
 *collapse=1.-*coherence;
 *direction=clamp(sum/5.,-1.,1.);
 double shock=tanh((fabs(velocity)+fabs(accel))/(atr+1e-12));
 double expansion=vol_change>1.?tanh(log(vol_change)):0.;
 *instability=unit(.5*(shock+expansion));
 return 1;
}

void tb_dse18_tracker_init(tb_dse18_tracker *t){if(t)memset(t,0,sizeof *t);}

int tb_dse18_tracker_update(tb_dse18_tracker *t,const tb_cal_packet *p,uint64_t asof,tb_dse18_evidence *out){
 if(!t||!p||!out)return 0;
 unsigned char wire[TB_CAL_RATIO_BYTES];
 if(!tb_cal_pack(p,wire,sizeof wire)||p->ratios.origin>asof||(t->initialized&&p->ratios.origin<=t->last_origin))return 0;
 if(t->initialized){
  if(p->calendar_id!=t->last_calendar_id||p->closures<t->last_closures||p->resets<t->last_resets||p->dependency_start<t->last_dependency_start)return 0;
  if(p->dependency_start!=t->last_dependency_start&&p->resets==t->last_resets)return 0;
  if(p->closures!=t->last_closures&&p->ratios.origin==t->last_origin+1u)return 0;
 }

 tb_dse18_tracker work=*t;
 tb_dse18_evidence e={0};
 e.origin=p->ratios.origin;e.asof=asof;
 double collapse[TB_FRAMES]={0},coherence[TB_FRAMES]={0},direction[TB_FRAMES]={0},instability[TB_FRAMES]={0};
 unsigned valid_mask=0;
 double weighted_collapse=0.,weighted_direction=0.,weighted_abs_direction=0.;
 double min_collapse=1.,max_collapse=0.;
 for(unsigned f=0;f<TB_FRAMES;f++){
  if(!frame_state(&p->ratios.frame[f],&collapse[f],&coherence[f],&direction[f],&instability[f]))continue;
  valid_mask|=1u<<f;feature(&e,TB_DSE18_F_COLLAPSE+f,collapse[f]);feature(&e,TB_DSE18_F_COHERENCE+f,coherence[f]);feature(&e,TB_DSE18_F_DIRECTION+f,direction[f]);feature(&e,TB_DSE18_F_INSTABILITY+f,instability[f]);
  double w=(double)frame_weights[f];weighted_collapse+=w*collapse[f];weighted_direction+=w*direction[f];weighted_abs_direction+=w*fabs(direction[f]);
  min_collapse=fmin(min_collapse,collapse[f]);max_collapse=fmax(max_collapse,collapse[f]);
 }
 e.frame_valid_mask=valid_mask;e.frame_missing_mask=((1u<<TB_FRAMES)-1u)&~valid_mask;
 e.essential_missing=(valid_mask&TB_DSE18_ESSENTIAL_FRAMES)!=TB_DSE18_ESSENTIAL_FRAMES;
 uint64_t age_minutes=asof-p->ratios.origin;
 e.stale=age_minutes>=2u;
 feature(&e,TB_DSE18_F_STALE_AGE,unit((double)age_minutes/(double)TB_DSE18_HISTORY));
 feature(&e,TB_DSE18_F_ESSENTIAL_MISSING,(double)e.essential_missing);feature(&e,TB_DSE18_F_STALE,(double)e.stale);

 unsigned valid_weight=0;
 for(unsigned f=0;f<TB_FRAMES;f++)if(valid_mask&(1u<<f))valid_weight+=frame_weights[f];
 feature(&e,TB_DSE18_F_AVAILABILITY,valid_weight?(double)valid_weight/(double)total_weight:0.);
 double mean=0.,dispersion=0.,contradiction=1.,corroboration=0.;
 if(valid_weight){
  mean=weighted_collapse/(double)valid_weight;
  double variance=0.;
  for(unsigned f=0;f<TB_FRAMES;f++)if(valid_mask&(1u<<f)){double d=collapse[f]-mean;variance+=(double)frame_weights[f]*d*d;}
  dispersion=sqrt(variance/(double)valid_weight);
  double risk_contradiction=unit(2.*dispersion);
  double alignment=weighted_abs_direction>1e-12?fabs(weighted_direction)/weighted_abs_direction:0.;
  double direction_strength=unit(weighted_abs_direction/(double)valid_weight*2.);
  double direction_contradiction=unit((1.-alignment)*direction_strength);
  contradiction=fmax(risk_contradiction,direction_contradiction);
  corroboration=e.essential_missing||valid_mask!=((1u<<TB_FRAMES)-1u)?0.:unit(mean*(1.-contradiction));
  feature(&e,TB_DSE18_F_COLLAPSE_MEAN,mean);feature(&e,TB_DSE18_F_COLLAPSE_MIN,min_collapse);feature(&e,TB_DSE18_F_COLLAPSE_MAX,max_collapse);
  feature(&e,TB_DSE18_F_COLLAPSE_DISPERSION,dispersion);feature(&e,TB_DSE18_F_CORROBORATION,corroboration);feature(&e,TB_DSE18_F_CONTRADICTION,contradiction);
  if(!(valid_mask&1u))corroboration=0.;else feature(&e,TB_DSE18_F_GUARD_COLLAPSE,collapse[0]);
  if((valid_mask&((1u<<4)|(1u<<5)))==((1u<<4)|(1u<<5)))feature(&e,TB_DSE18_F_ANCHOR_COLLAPSE,.5*(collapse[4]+collapse[5]));
 }
 double uncertainty=valid_weight?fmax(1.-(double)valid_weight/(double)total_weight,contradiction):1.;
 if(e.stale||e.essential_missing)uncertainty=1.;
 feature(&e,TB_DSE18_F_UNCERTAINTY,unit(uncertainty));

 e.missing_open_reset=work.initialized&&p->resets!=work.last_resets;
 unsigned continuity=work.initialized&&p->ratios.origin!=work.last_origin+1u;
 e.closure_break=work.initialized&&p->closures!=work.last_closures;
 unsigned discontinuity=continuity||e.missing_open_reset||e.closure_break;
 e.evidence_ready=valid_mask==((1u<<TB_FRAMES)-1u)&&!e.stale&&!discontinuity;
 if(e.frame_missing_mask)e.unknown_reason|=TB_DSE18_UNKNOWN_FRAME;
 if(e.essential_missing)e.unknown_reason|=TB_DSE18_UNKNOWN_ESSENTIAL;
 if(e.stale)e.unknown_reason|=TB_DSE18_UNKNOWN_STALE;
 if(valid_weight&&contradiction>TB_DSE18_CONTRADICTION_LIMIT)e.unknown_reason|=TB_DSE18_UNKNOWN_CONTRADICTION;
 if(e.closure_break)e.unknown_reason|=TB_DSE18_UNKNOWN_CLOSURE;
 if(e.missing_open_reset)e.unknown_reason|=TB_DSE18_UNKNOWN_MISSING_OPEN;
 if(continuity&&!e.closure_break&&!e.missing_open_reset)e.unknown_reason|=TB_DSE18_UNKNOWN_CONTINUITY;
 int confirmed_evidence=e.evidence_ready&&!e.unknown_reason;
 if(!confirmed_evidence||discontinuity)clear_ring(&work);
 else append(&work,p->ratios.origin,mean);

 int risk_hit=confirmed_evidence&&mean>=TB_DSE18_COLLAPSE_THRESHOLD&&corroboration>=TB_DSE18_CORROBORATION_THRESHOLD&&contradiction<=TB_DSE18_CONTRADICTION_LIMIT;
 if(risk_hit){if(work.risk_streak<TB_DSE18_HISTORY)work.risk_streak++;}else work.risk_streak=0;
 if(work.risk_streak>=TB_DSE18_RECOVERY_RUNS)work.episode_active=1;

 int calm_hit=work.episode_active&&confirmed_evidence&&mean<=TB_DSE18_CALM_THRESHOLD&&corroboration<=TB_DSE18_CALM_THRESHOLD&&contradiction<=TB_DSE18_CALM_THRESHOLD&&uncertainty<=TB_DSE18_CALM_THRESHOLD;
 if(calm_hit)work.calm_streak++;else work.calm_streak=0;
 e.recovery_confirmed=0;
 if(work.episode_active&&work.calm_streak>=TB_DSE18_RECOVERY_RUNS){work.episode_active=0;work.calm_streak=0;e.recovery_confirmed=1;}
 e.transient=risk_hit&&!work.episode_active;
 e.persistent=work.episode_active;
 e.risk_streak=work.risk_streak;e.calm_streak=e.recovery_confirmed?TB_DSE18_RECOVERY_RUNS:work.calm_streak;
 if(e.unknown_reason)e.state=TB_DSE18_UNKNOWN;
 else if(e.recovery_confirmed)e.state=TB_DSE18_CLEAR;
 else if(work.episode_active)e.state=work.calm_streak?TB_DSE18_RECOVERING:TB_DSE18_PERSISTENT_STATE;
 else if(e.transient)e.state=TB_DSE18_TRANSIENT_STATE;
 else e.state=TB_DSE18_CLEAR;

 feature(&e,TB_DSE18_F_RISK_STREAK,(double)e.risk_streak/(double)TB_DSE18_HISTORY);
 feature(&e,TB_DSE18_F_CALM_STREAK,(double)e.calm_streak/(double)TB_DSE18_RECOVERY_RUNS);
 feature(&e,TB_DSE18_F_RECOVERY_PROGRESS,e.recovery_confirmed?1.:work.episode_active?(double)work.calm_streak/(double)TB_DSE18_RECOVERY_RUNS:0.);
 feature(&e,TB_DSE18_F_RECOVERY_CONFIRMED,(double)e.recovery_confirmed);
 feature(&e,TB_DSE18_F_CLOSURE_BREAK,(double)e.closure_break);feature(&e,TB_DSE18_F_MISSING_OPEN_RESET,(double)e.missing_open_reset);
 if(work.used){
  double short_mean=window_mean(&work,TB_DSE18_SHORT_WINDOW),long_mean=window_mean(&work,TB_DSE18_LONG_WINDOW);
  feature(&e,TB_DSE18_F_SHORT_MEAN,short_mean);feature(&e,TB_DSE18_F_LONG_MEAN,long_mean);
  feature(&e,TB_DSE18_F_PERSISTENCE,fmin(short_mean,long_mean));feature(&e,TB_DSE18_F_TRANSIENT_EXCESS,fmax(0.,short_mean-long_mean));
  feature(&e,TB_DSE18_F_RECOVERY_SLOPE,clamp(long_mean-short_mean,-1.,1.));
 }
 work.initialized=1;work.last_origin=p->ratios.origin;work.last_closures=p->closures;work.last_resets=p->resets;work.last_calendar_id=p->calendar_id;work.last_dependency_start=p->dependency_start;
 *t=work;*out=e;return 1;
}

int tb_dse18_panel_evaluate(const double *risk,const unsigned char *valid,size_t n,tb_dse18_panel *out){
 if(!out)return 0;
 *out=(tb_dse18_panel){0};
 if(!risk||!valid||!n||n>TB_DSE18_PANEL_MAX)return 0;
 double sum=0.,maximum=0.;
 for(size_t i=0;i<n;i++){
  if(valid[i]>1){*out=(tb_dse18_panel){0};return 0;}
  if(!valid[i])continue;
  if(!isfinite(risk[i])||risk[i]<0||risk[i]>1){*out=(tb_dse18_panel){0};return 0;}
  sum+=risk[i];maximum=fmax(maximum,risk[i]);out->available++;
 }
 if(!out->available){*out=(tb_dse18_panel){0};return 0;}
 out->n=(unsigned)n;out->mean=sum/(double)out->available;out->maximum=maximum;
 double variance=0.;
 for(size_t i=0;i<n;i++)if(valid[i]){double d=risk[i]-out->mean;variance+=d*d;}
 out->dispersion=sqrt(variance/(double)out->available);
 out->contradiction=unit(2.*out->dispersion);
 double missing=(double)(n-out->available)/(double)n;
 out->uncertainty=fmax(missing,out->contradiction);
 out->corroboration=unit(out->mean*(1.-out->contradiction)*(1.-missing));
 return 1;
}
