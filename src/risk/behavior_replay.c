#include "trading_bot/behavior_replay.h"
#include <math.h>
_Static_assert(TB_FRAMES==TB_MB_FRAMES&&TB_RATIO_WIDTH==TB_MB_WIDTH,"ratio ABI");
static int pos(double x){return isfinite(x)&&x>0;}
int tb_mb_replay_start(const tb_mb_benchmark *b,const tb_cal_observer *o,tb_mb_replay_clock *out){
 if(!b||!o||!out||!tb_mb_forecast_valid(&b->forecast)||b->forecast.ratio_version!=TB_CAL_RATIO_VERSION||b->forecast.calendar_id!=o->calendar.calendar_id||b->forecast.origin!=o->calendar.book.last||b->forecast.reference!=o->calendar.book.price||!pos(o->calendar.book.price))return 0;
 tb_cal_packet p;if(!tb_cal_observer_packet(o,50,&p))return 0;
 *out=(tb_mb_replay_clock){.origin=p.ratios.origin,.last=p.ratios.origin,.calendar_id=p.calendar_id,.source_id=b->forecast.source_id,.instrument_id=b->forecast.instrument_id,.node_id=b->binding.node_id,.position_id=b->binding.position_id,.capture_id=b->forecast.capture_id,.initial_closures=p.closures,.initial_resets=p.resets,.initial_price=o->calendar.book.price,.last_price=o->calendar.book.price};return 1;
}
int tb_mb_replay_step(tb_mb_replay_clock *s,const tb_cal_observer *o,const tb_mb_benchmark *b,uint64_t revision,uint64_t observed_ms,unsigned min,tb_mb_observation *out){
 if(!s||!o||!b||!out||s->held||min<50||s->calendar_id!=o->calendar.calendar_id||s->calendar_id!=b->forecast.calendar_id||s->capture_id!=b->forecast.capture_id||s->origin!=b->forecast.origin||s->initial_price!=b->forecast.reference||!tb_mb_matches(b,s->node_id,s->position_id,revision,s->source_id,s->instrument_id,b->binding.opened_ms,b->binding.deadline_ms,(unsigned)b->binding.side,b->binding.entry))return TB_MB_REPLAY_INVALID;
 const tb_calendar_book *c=&o->calendar;uint64_t t=c->book.last;
 if(t<=s->last||observed_ms/60000!=t||observed_ms>b->binding.deadline_ms||!pos(c->book.price))return TB_MB_REPLAY_INVALID;
 uint64_t gap=t-s->last;
 if(c->resets!=s->initial_resets||c->transition==TB_CAL_MISSING||c->transition==TB_CAL_FIRST){s->held=1;return TB_MB_REPLAY_DATA_HOLD;}
 if(c->transition==TB_CAL_CLOSURE){
  if(gap<=1||c->closures!=s->initial_closures+1||o->reopened!=t||o->closed_minutes!=gap-1||!isfinite(o->closure_jump_bps)){s->held=1;return TB_MB_REPLAY_DATA_HOLD;}
  s->last=t;s->trading_minutes++;s->closures++;s->closed_minutes+=gap-1;s->last_jump_bps=o->closure_jump_bps;s->last_price=c->book.price;s->held=1;return TB_MB_REPLAY_CLOSURE_HOLD;
 }
 if(c->transition!=TB_CAL_CONTIGUOUS||gap!=1||c->closures!=s->initial_closures){s->held=1;return TB_MB_REPLAY_DATA_HOLD;}
 s->last=t;s->trading_minutes++;s->last_price=c->book.price;
 unsigned k=0;for(;k<TB_MB_KNOTS;k++)if(b->forecast.knot[k].trading_minutes==s->trading_minutes)break;
 if(k==TB_MB_KNOTS)return TB_MB_REPLAY_ADVANCED;
 tb_cal_packet p;if(!tb_cal_observer_packet(o,min,&p))return TB_MB_REPLAY_NO_PACKET;
 tb_mb_observation z={.source_id=s->source_id,.instrument_id=s->instrument_id,.node_id=s->node_id,.position_id=s->position_id,.revision=revision,.origin=t,.observed_ms=observed_ms,.ratio_version=p.ratios.version,.calendar_id=p.calendar_id,.trading_minutes=s->trading_minutes,.wall_minutes=t-s->origin,.closures=s->closures,.price=c->book.price};
 for(unsigned j=0;j<TB_MB_FRAMES;j++){z.mask[j]=p.ratios.frame[j].mask;for(unsigned i=0;i<TB_MB_WIDTH;i++)z.ratio[j][i]=p.ratios.frame[j].v[i];}
 *out=z;return TB_MB_REPLAY_OBSERVATION;
}
