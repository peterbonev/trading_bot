#include "trading_bot/behavior_quote_replay.h"
#include <assert.h>
#include <stdio.h>
int main(void){
 tb_qr_policy k={7,120000,60000,.001,.005,2,3,1};
 for(int side=-1;side<=1;side+=2){
  tb_qr_position p={1,1,60001,119999,side,100,100-side,100+side,2};
  tb_qr_state s;assert(tb_qr_begin(&p,&k,&s));
  tb_qr_event e={{60001,99.999,100.001},7,1,98,102,0};
  assert(!tb_qr_step_seq(&s,&e,11));
  assert(!tb_qr_anchor(&s,0)&&!tb_qr_anchor(&s,UINT64_MAX));
  assert(tb_qr_anchor(&s,10)&&!tb_qr_anchor(&s,10));
  assert(!tb_qr_step(&s,&e)&&!tb_qr_step_seq(&s,&e,10));
  assert(tb_qr_step_seq(&s,&e,11)&&s.result.status==TB_QR_ACTIVE);
  e.quote.bid=side==1?101:98.998;e.quote.ask=side==1?101.002:99;
  assert(tb_qr_step_seq(&s,&e,12)&&s.result.status==TB_QR_CLOSED&&s.result.reason==TB_QR_TARGET&&s.result.close_ms==60001);
  assert(tb_qr_begin(&p,&k,&s)&&tb_qr_anchor(&s,10));
  assert(tb_qr_step_seq(&s,&e,12)&&s.result.status==TB_QR_UNRESOLVED&&s.result.reason==TB_QR_GAP);
 }
 puts("anchored quote kernel: mirrored same-ms target, ordinal rejection, gap unresolved PASS");
}
