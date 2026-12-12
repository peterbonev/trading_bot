#include "trading_bot/behavior_quote_replay.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
static tb_qr_policy k={1,180000,1000,.01,.05,2,3,1};
static tb_qr_position p={1,1,120000,122000,1,100,99,101,2};
static tb_qr_event event(uint64_t ms,double bid,double ask){return (tb_qr_event){{ms,bid,ask},1,ms/60000,90,110,0};}
static void eq(double a,double b){assert(fabs(a-b)<1e-9);}
int main(void){
 tb_qr_state s;tb_qr_event e;
 assert(tb_qr_begin(&p,&k,&s));e=event(120500,98.5,98.6);e.halted=1;
 assert(tb_qr_step(&s,&e)&&s.result.reason==TB_QR_STOP&&s.result.status==TB_QR_CLOSED);eq(s.result.fill,98.5*.9997);eq(s.result.cost_per_unit,.02);eq(s.result.net_currency,(s.result.fill-100-.02)*2);
 assert(tb_qr_begin(&p,&k,&s));e=event(120500,101.5,101.6);assert(tb_qr_step(&s,&e)&&s.result.reason==TB_QR_TARGET);eq(s.result.fill,101*.9997);
 tb_qr_position shortp=p;shortp.side=-1;shortp.sl=101;shortp.tp=99;
 assert(tb_qr_begin(&shortp,&k,&s));e=event(120500,98.4,98.5);assert(tb_qr_step(&s,&e)&&s.result.reason==TB_QR_TARGET);eq(s.result.fill,99*1.0003);
 assert(tb_qr_begin(&shortp,&k,&s));e=event(120500,101.4,101.5);assert(tb_qr_step(&s,&e)&&s.result.reason==TB_QR_STOP);eq(s.result.fill,101.5*1.0003);
 assert(tb_qr_begin(&p,&k,&s));e=event(120500,100.2,100.3);assert(tb_qr_step(&s,&e));assert(!tb_qr_step(&s,&e));
 assert(!tb_qr_amend(&s,1,120800,98.9,100.8,TB_QR_ACCEPT));assert(!tb_qr_amend(&s,1,120800,99.503,100.8,TB_QR_ACCEPT));assert(!tb_qr_amend(&s,2,120800,99.5,100.8,TB_QR_ACCEPT));
 assert(tb_qr_amend(&s,1,120800,99.5,100.8,TB_QR_ACCEPT)&&s.position.revision==2);assert(!tb_qr_amend(&s,2,120800,99.6,100.7,TB_QR_ACCEPT));
 e=event(121000,99.4,99.5);assert(tb_qr_step(&s,&e)&&s.result.reason==TB_QR_STOP);eq(s.result.cost_per_unit,.03);
 assert(tb_qr_begin(&p,&k,&s));e=event(120500,100.2,100.3);assert(tb_qr_step(&s,&e));assert(tb_qr_amend(&s,1,120800,99.5,100.8,TB_QR_REJECT)&&s.position.revision==1&&s.result.rejected==1);
 e=event(121000,100.2,100.3);assert(tb_qr_step(&s,&e));assert(tb_qr_amend(&s,1,121500,99.5,100.8,TB_QR_UNKNOWN)&&s.result.status==TB_QR_UNRESOLVED);assert(!tb_qr_close(&s));
 assert(tb_qr_begin(&p,&k,&s));e=event(121001,98,98.1);assert(tb_qr_step(&s,&e)&&s.result.reason==TB_QR_GAP&&s.result.status==TB_QR_UNRESOLVED&&!s.result.close_ms);
 assert(tb_qr_begin(&p,&k,&s));e=event(120500,100,100.1);e.band_origin--;assert(tb_qr_step(&s,&e)&&s.result.reason==TB_QR_BAND);
 assert(tb_qr_begin(&p,&k,&s));e=event(121000,100,100.1);assert(tb_qr_step(&s,&e));e=event(122000,100,100.1);assert(tb_qr_step(&s,&e)&&s.result.reason==TB_QR_DEADLINE);
 assert(tb_qr_begin(&p,&k,&s));e=event(120500,100,100.1);e.halted=1;assert(tb_qr_step(&s,&e)&&s.result.reason==TB_QR_HALT);
 assert(tb_qr_begin(&p,&k,&s));e=event(120500,100,100.1);assert(tb_qr_step(&s,&e)&&tb_qr_close(&s)&&s.result.reason==TB_QR_CONSULTANT);
 assert(tb_qr_begin(&p,&k,&s));assert(tb_qr_unresolve(&s,TB_QR_INCOMPLETE)&&!s.result.close_ms);
 assert(tb_qr_begin(&p,&k,&s));e=event(120500,100.2,100.3);
 assert(tb_qr_step_seq(&s,&e,100));assert(!tb_qr_step_seq(&s,&e,100));assert(!tb_qr_step(&s,&e));
 e.quote.bid=98.8;e.quote.ask=98.9;assert(tb_qr_step_seq(&s,&e,101)&&s.result.reason==TB_QR_STOP&&s.result.close_ms==120500);
 assert(tb_qr_begin(&p,&k,&s));e=event(120500,100.2,100.3);assert(tb_qr_step_seq(&s,&e,100));assert(tb_qr_step_seq(&s,&e,102)&&s.result.status==TB_QR_UNRESOLVED&&s.result.reason==TB_QR_GAP);
 puts("quote replay PASS: mirrored fills, gap hold, quote priority, revision/ack, costs and guard exits");return 0;
}
