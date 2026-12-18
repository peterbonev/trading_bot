#ifndef TB_OBSERVATION_H
#define TB_OBSERVATION_H
#include "trading_bot/indicators.h"
#define TB_OBS_CAP 241u
#define TB_OBS_FEATURES 1902u
/* V2 is a research input contract, not compatible with A4NN0001 weights.
 * Trailing buckets end at origin (not necessarily UTC boundaries). */
typedef struct { tb_indicator_book indicators; tb_bar ring[TB_OBS_CAP]; unsigned next,count; } tb_observer;
typedef struct { uint64_t origin; unsigned version,window,n; double v[TB_OBS_FEATURES]; } tb_observation;
typedef struct { uint64_t origin; unsigned present,ready,bull,bear,confirmed,depth; int anchor; tb_indicators frame[TB_FRAMES]; } tb_trend_view;
int tb_observer_push(tb_observer *o,tb_bar b,uint64_t asof);
/* Copies exactly window+1 contiguous bars, oldest first; no partial success. */
int tb_observer_bars(const tb_observer *o,unsigned window,tb_bar *out,size_t cap);
/* window=60 (474 features) or 240 (1902). No padding in active prefix. */
/* Caller supplies window+1 actual completed contiguous bars. */
int tb_observation_from_bars(const tb_bar *bars,unsigned window,tb_observation *out);
int tb_observer_features(const tb_observer *o,unsigned window,tb_observation *out);
/* Read H4/H1 anchor, then validate consecutive agreement M1 to H4.
 * min_contiguous is policy, not trained; count>=50 and finite evidence required. */
int tb_observer_trend(const tb_observer *o,unsigned min_contiguous,tb_trend_view *out);
#endif
