#include "trading_bot/behavior_stream_replay.h"
int tb_mb_stream_run(FILE *file,const tb_mb_stream_plan *p,tb_cal_observer *o,
 const tb_mb_lifecycle *initial,const tb_qr_policy *k,double qty,
 unsigned ack,unsigned min,const tb_mb_policy *mp,const tb_pc_model *model,
 const tb_me_bank *bank,const tb_pc_policy *pc,tb_mb_pair *pair,tb_mb_pair_result *out){
 if(!file||!p||!o||!initial||!k||!pair||!out||!mp||!pc||min<50||
    ack<TB_QR_ACCEPT||ack>TB_QR_UNKNOWN||!p->entry_sequence||
    p->entry_sequence>=p->expected_rows||p->start>=p->end||
    p->end>UINT64_MAX/60000||p->basis>TB_QSEQ_MID||
    !p->source_id||!p->instrument_id||!o->calendar.sessions||!o->calendar.n)return 0;
 const tb_mb_forecast *f=&initial->benchmark.forecast;
 const tb_mb_binding *b=&initial->benchmark.binding;
 if(p->source_id!=f->source_id||p->instrument_id!=f->instrument_id||
    o->calendar.calendar_id!=f->calendar_id||o->calendar.book.last!=p->start||
    f->origin!=p->start||b->opened_ms/60000!=p->start||
    p->start<o->calendar.coverage_start||p->end>o->calendar.coverage_end||
    p->end*60000>k->session_end_ms)return 0;
 /* A position may not cross a scheduled closure. Separate sessions are
  * separate replay windows. The caller maps session_id to this calendar. */
 size_t i=0;while(i<o->calendar.n&&o->calendar.sessions[i].end<=p->start)i++;
 if(i==o->calendar.n||o->calendar.sessions[i].start>p->start||
    o->calendar.sessions[i].end<p->end||o->calendar.sessions[i].end>UINT64_MAX/60000||k->session_end_ms>o->calendar.sessions[i].end*60000)return 0;
 tb_qseq_reader reader;tb_tick_m1 bars;
 if(!tb_qseq_open(&reader,file)||!tb_tick_m1_init(&bars,o->calendar.sessions,o->calendar.n,p->start,p->end,p->basis)||
    !tb_mb_pair_begin(pair,initial,k,qty))return 0;
 tb_qseq_row row;tb_bar bar;int rc;uint64_t last=p->start*60000;
 unsigned anchored=0;
 while((rc=tb_qseq_next(&reader,&row))==TB_QSEQ_ROW){
  uint64_t now=row.quote.timestamp_ms,minute=now/60000;
  if(row.sequence>p->expected_rows||now<last||now-last>k->max_gap_ms||
     minute-last/60000>1||(row.sequence==1&&minute!=p->start))goto fail;
  int x=tb_tick_m1_push(&bars,&row,&bar);
  if(x==TB_M1_ERROR||(x==TB_M1_BAR&&
     (bar.t!=minute||!tb_cal_observer_push(o,bar,minute))))goto fail;
  last=now;
  if(row.sequence<p->entry_sequence){if(now>b->opened_ms)goto fail;continue;}
  if(row.sequence==p->entry_sequence){
   if(now!=b->opened_ms||b->entry!=(b->side==1?row.quote.ask:row.quote.bid)||
      !tb_mb_pair_anchor(pair,row.sequence))goto fail;
   anchored=1;continue;
  }
  if(!anchored||!tb_mb_pair_step_seq(pair,o,&row.quote,row.sequence,k->session_id,0,ack,min,mp,model,bank,pc))goto fail;
 }
 if(rc!=TB_QSEQ_END||reader.sequence!=p->expected_rows||!anchored||
    last/60000!=p->end-1||p->end*60000-last>k->max_gap_ms||
    tb_tick_m1_finish(&bars,p->end,&bar)!=TB_M1_BAR||bar.t!=p->end||
    !tb_cal_observer_push(o,bar,p->end)||!tb_mb_pair_end(pair,out))goto fail;
 return 1;
fail:
 pair->ready=0;return 0;
}
