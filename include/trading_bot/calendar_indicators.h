#ifndef TB_CALENDAR_INDICATORS_H
#define TB_CALENDAR_INDICATORS_H
#include "trading_bot/indicators.h"
/* Calendar intervals are UTC wall-minute boundaries [start,end). A completed
 * M1 candle at t represents [t-1,t). Caller owns immutable verified calendar. */
typedef struct {uint64_t start,end;} tb_open_interval;
enum {TB_CAL_FIRST,TB_CAL_CONTIGUOUS,TB_CAL_CLOSURE,TB_CAL_MISSING};
typedef struct {
 tb_indicator_book book;
 const tb_open_interval *sessions;size_t n,index;
 uint64_t coverage_start,coverage_end,calendar_id,run_minutes,closures,resets;
 unsigned transition;
} tb_calendar_book;
/* Separate experimental state; never pass book to legacy ratio/HF-X pipeline. */
int tb_calendar_init(tb_calendar_book *b,const tb_open_interval *sessions,size_t n,uint64_t start,uint64_t end,uint64_t calendar_id);
int tb_calendar_push(tb_calendar_book *b,tb_bar bar,uint64_t asof);
/* UTC freshness still required; readiness also requires 241 actual contiguous
 * M1 bars. No synthetic bars or compressed-time trailing feature construction. */
int tb_calendar_snapshot(const tb_calendar_book *b,unsigned frame,tb_indicators *out);
int tb_calendar_ready(const tb_calendar_book *b,unsigned min_trading_bars);
#endif
