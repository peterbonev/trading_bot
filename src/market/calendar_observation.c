#include "trading_bot/calendar_observation.h"
#include <math.h>
#include <string.h>
int tb_cal_observer_init(tb_cal_observer *o,const tb_open_interval *sessions,size_t n,uint64_t start,uint64_t end,uint64_t id){
 if(!o||!tb_calendar_init(&o->calendar,sessions,n,start,end,id))return 0;
 memset(o->ring,0,sizeof o->ring);o->next=o->count=0;o->dependency_start=o->reopened=o->closed_minutes=0;o->closure_jump_bps=0;return 1;
}
int tb_cal_observer_push(tb_cal_observer *o,tb_bar b,uint64_t asof){
 if(!o)return 0;
 uint64_t prev=o->calendar.book.last;double close=o->calendar.book.price;
 if(!tb_calendar_push(&o->calendar,b,asof))return 0;
 unsigned kind=o->calendar.transition;
 if(kind!=TB_CAL_CONTIGUOUS)o->next=o->count=0;
 if(kind==TB_CAL_FIRST||kind==TB_CAL_MISSING){o->dependency_start=b.t-1;o->reopened=o->closed_minutes=0;o->closure_jump_bps=0;}
 if(kind==TB_CAL_CLOSURE){o->reopened=b.t;o->closed_minutes=b.t-prev-1;o->closure_jump_bps=10000*(log(b.o)-log(close));}
 o->ring[o->next]=b;o->next=(o->next+1)%TB_OBS_CAP;if(o->count<TB_OBS_CAP)o->count++;return 1;
}
static int metadata(const tb_cal_packet *p){
 uint64_t t=p->ratios.origin;
 if(!p->calendar_id||p->ratios.version!=TB_CAL_RATIO_VERSION||p->dependency_start>=t||p->run_minutes<241||p->run_minutes>t-p->dependency_start||!isfinite(p->closure_jump_bps))return 0;
 if(p->reopened){if(!p->closures||!p->closed_minutes||p->reopened>t||p->reopened<=p->dependency_start||p->closed_minutes>=p->reopened-p->dependency_start||p->run_minutes!=t-p->reopened+1)return 0;}
 else if(p->closed_minutes||p->closure_jump_bps!=0||p->run_minutes!=t-p->dependency_start)return 0;
 for(unsigned f=0;f<TB_FRAMES;f++){uint64_t d=tb_frame_minutes[f],at=t/d*d;
  if(at<=p->dependency_start||p->count[f]<50||p->count[f]>(at-p->dependency_start)/d||p->elapsed[f]<d||p->elapsed[f]%d||p->elapsed[f]>at-p->dependency_start-d)return 0;
 }
 return p->count[0]>=p->run_minutes&&p->elapsed[0]==1;
}
int tb_cal_observer_packet(const tb_cal_observer *o,unsigned min,tb_cal_packet *out){
 if(!out)return 0;
 *out=(tb_cal_packet){0};if(!o||o->count!=TB_OBS_CAP||o->next>=TB_OBS_CAP||!tb_calendar_ready(&o->calendar,min))return 0;
 tb_bar b[TB_OBS_CAP];for(unsigned i=0;i<TB_OBS_CAP;i++)b[i]=o->ring[(o->next+i)%TB_OBS_CAP];
 tb_observation tr;if(!tb_observation_from_bars(b,240,&tr))return 0;
 tb_cal_packet z={0};if(!tb_ratio_encode(&o->calendar.book,&tr,min,&z.ratios))return 0;
 z.ratios.version=TB_CAL_RATIO_VERSION;z.calendar_id=o->calendar.calendar_id;z.dependency_start=o->dependency_start;z.run_minutes=o->calendar.run_minutes;z.closures=o->calendar.closures;z.resets=o->calendar.resets;z.reopened=o->reopened;z.closed_minutes=o->closed_minutes;z.closure_jump_bps=o->closure_jump_bps;
 for(unsigned f=0;f<TB_FRAMES;f++){const tb_frame_state *s=&o->calendar.book.frame[f];if(s->used<2)return 0;z.count[f]=s->last.consecutive;z.elapsed[f]=s->bars[s->used-1].t-s->bars[s->used-2].t;}
 if(!metadata(&z))return 0;
 *out=z;return 1;
}
static void put(unsigned char *p,uint64_t x){for(unsigned i=0;i<8;i++)p[i]=(unsigned char)(x>>(8*i));}
static uint64_t get(const unsigned char *p){uint64_t x=0;for(unsigned i=0;i<8;i++)x|=(uint64_t)p[i]<<(8*i);return x;}
int tb_cal_pack(const tb_cal_packet *p,unsigned char *out,size_t n){
 if(!p||!out||n!=TB_CAL_RATIO_BYTES||!metadata(p))return 0;
 tb_ratio_packet base=p->ratios;base.version=TB_RATIO_VERSION;if(!tb_ratio_pack(&base,out,TB_RATIO_WIRE_BYTES))return 0;
 memcpy(out,"TBRATIO2",8);put(out+16,TB_CAL_RATIO_VERSION);unsigned char *q=out+TB_RATIO_WIRE_BYTES;
 uint64_t bits;double jump=p->closure_jump_bps==0?0:p->closure_jump_bps;memcpy(&bits,&jump,8);
 const uint64_t m[]={p->calendar_id,p->dependency_start,p->run_minutes,p->closures,p->resets,p->reopened,p->closed_minutes,bits};
 for(unsigned i=0;i<8;i++,q+=8)put(q,m[i]);
 for(unsigned f=0;f<TB_FRAMES;f++,q+=8)put(q,p->count[f]);
 for(unsigned f=0;f<TB_FRAMES;f++,q+=8)put(q,p->elapsed[f]);
 return 1;
}
int tb_cal_unpack(const unsigned char *in,size_t n,tb_cal_packet *out){
 if(!in||!out||n!=TB_CAL_RATIO_BYTES||memcmp(in,"TBRATIO2",8)||get(in+16)!=TB_CAL_RATIO_VERSION)return 0;
 unsigned char bytes[TB_RATIO_WIRE_BYTES];memcpy(bytes,in,sizeof bytes);memcpy(bytes,"TBRATIO1",8);put(bytes+16,TB_RATIO_VERSION);
 tb_cal_packet z={0};if(!tb_ratio_unpack(bytes,sizeof bytes,&z.ratios))return 0;z.ratios.version=TB_CAL_RATIO_VERSION;
 const unsigned char *q=in+TB_RATIO_WIRE_BYTES;z.calendar_id=get(q);z.dependency_start=get(q+8);z.run_minutes=get(q+16);z.closures=get(q+24);z.resets=get(q+32);z.reopened=get(q+40);z.closed_minutes=get(q+48);uint64_t bits=get(q+56);if(bits==UINT64_C(1)<<63)return 0;memcpy(&z.closure_jump_bps,&bits,8);q+=64;
 for(unsigned f=0;f<TB_FRAMES;f++,q+=8)z.count[f]=get(q);
 for(unsigned f=0;f<TB_FRAMES;f++,q+=8)z.elapsed[f]=get(q);
 if(!metadata(&z))return 0;
 *out=z;return 1;
}
