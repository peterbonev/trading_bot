#ifndef TB_INDICATORS_H
#define TB_INDICATORS_H
#include <stdint.h>
#include <stddef.h>
#define TB_FRAMES 6
#define TB_HISTORY 200
/* UTC epoch minute of completed candle; one book per instrument. */
typedef struct { uint64_t t; double o,h,l,c; } tb_bar;
typedef struct { unsigned n; double value; } tb_wilder;
typedef struct {
    uint64_t at,count,consecutive;
    int regime,di;
    unsigned pivot_valid,ma_mask,patterns,ma_cross_up,ma_cross_down;
    double close,macd,rsi,roc,adx,atr,bb_mean,bb_sd,lower,upper,momentum[3],pivot[7],ma[4];
} tb_indicators;
/* MA cross bits: 25/50, 25/100, 25/200, 50/100, 50/200, 100/200. */
enum { TB_DOJI=1, TB_BULL_ENGULF=2, TB_BEAR_ENGULF=4, TB_MORNING_STAR=8, TB_EVENING_STAR=16, TB_RISING_THREE=32, TB_FALLING_THREE=64, TB_FOUR_UP=128, TB_FOUR_DOWN=256 };
typedef struct {
    tb_bar bars[TB_HISTORY]; unsigned used,macd_n;
    double ema[3],signal; tb_wilder w[6]; tb_indicators last;
} tb_frame_state;
typedef struct { tb_bar bar; uint64_t first,last; unsigned count,valid; } tb_bucket;
typedef struct { uint64_t last; double price; tb_frame_state frame[TB_FRAMES]; tb_bucket bucket[TB_FRAMES]; } tb_indicator_book;
extern const unsigned tb_frame_minutes[TB_FRAMES];
/* Zero-initialize book. Returns 1 on accepted completed M1 bar; invalid input
 * leaves book unchanged. Gaps retain observed indicator state, reset consecutive
 * readiness and invalidate incomplete buckets. Snapshot rejects stale frames. */
int tb_indicator_push(tb_indicator_book *book,tb_bar bar,uint64_t asof);
int tb_indicator_snapshot(const tb_indicator_book *book,unsigned frame,tb_indicators *out);
#endif
