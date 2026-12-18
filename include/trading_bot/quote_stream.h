#ifndef TB_QUOTE_STREAM_H
#define TB_QUOTE_STREAM_H
#include <stdio.h>
#include "trading_bot/quote.h"
#include "trading_bot/calendar_indicators.h"
#define TB_QSEQ_RECORD_BYTES 32u
enum {TB_QSEQ_ERROR=-1,TB_QSEQ_END=0,TB_QSEQ_ROW=1};
typedef struct {uint64_t sequence;tb_quote quote;} tb_qseq_row;
typedef struct {FILE *file;uint64_t sequence,last_ms;unsigned ready,ended,failed;} tb_qseq_reader;
/* Borrowed binary FILE at stream start. Reader never owns/closes it.
 * Validate exact magic, sequence starts at one, finite positive uncrossed
 * quotes, nondecreasing milliseconds. Empty/truncated input is ERROR.
 * Structural validation only: caller verifies digest, feed and coverage. */
int tb_qseq_open(tb_qseq_reader *s,FILE *file);
int tb_qseq_next(tb_qseq_reader *s,tb_qseq_row *out);
enum {TB_QSEQ_BID,TB_QSEQ_ASK,TB_QSEQ_MID};
enum {TB_M1_ERROR=-1,TB_M1_BUFFERED=0,TB_M1_BAR=1};
typedef struct {
 const tb_open_interval *sessions;size_t n,index;
 uint64_t start,end,sequence,last_ms;
 tb_bar current;unsigned basis,ready,active,ended;
} tb_tick_m1;
/* One authenticated feed, explicit UTC minute window and price basis.
 * No synthetic bars, sorting or forward fill. Borrow immutable calendar. */
int tb_tick_m1_init(tb_tick_m1 *s,const tb_open_interval *sessions,size_t n,uint64_t start,uint64_t end,unsigned basis);
/* On first tick of a later minute, emit only the previous observed bar.
 * Deliver emitted bar to observer BEFORE processing the new executable quote.
 * Invalid input leaves state/output unchanged. */
int tb_tick_m1_push(tb_tick_m1 *s,const tb_qseq_row *row,tb_bar *out);
/* EOF alone is not a watermark. Caller certifies coverage through end.
 * Final flush only when watermark equals declared end in UTC minutes. */
int tb_tick_m1_finish(tb_tick_m1 *s,uint64_t watermark,tb_bar *out);
#endif
