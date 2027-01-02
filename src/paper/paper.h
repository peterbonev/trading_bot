/* Paper trading bot: simulated orders only. This module has no order authority,
 * holds no credentials and contains no way to send an order anywhere. */
#ifndef TB_PAPER_H
#define TB_PAPER_H
#include "trading_bot/calendar_observation.h"
#include <stddef.h>
#include <stdio.h>

#define TBP_SIMPLE 10
#define TBP_NEWS 6
#define TBP_LINEAR 40
#define TBP_TREE_IN 52
#define TBP_MAX_TREES 256
#define TBP_MAX_NODES 31
#define TBP_STRIDE 5u
#define TBP_AVG_BARS (20u*1440u)
#define TBP_HISTORY (TBP_AVG_BARS+1440u)
#define TBP_MAX_EVENTS 8192

/* ---- model ---- */
typedef struct{int leaf,feature,missing_left,left,right;double threshold,value;}tbp_node;
typedef struct{
 double edges[4],intercept,baseline,mean[TBP_LINEAR],sd[TBP_LINEAR],coef[TBP_LINEAR];
 int n_trees,n_nodes[TBP_MAX_TREES];tbp_node node[TBP_MAX_TREES][TBP_MAX_NODES];
}tbp_model;
int tbp_model_load(tbp_model *m,const char *path);
/* ratios[f][i] are NaN where masked. Returns log(next-hour volatility in bps + 0.5). */
double tbp_model_predict(const tbp_model *m,const double simple[TBP_SIMPLE],const float ratios[TB_FRAMES][TB_RATIO_WIDTH],const double news[TBP_NEWS]);

/* ---- release schedule (times are UTC epoch minutes) ---- */
typedef struct{int64_t minute;char currency[4];char title[60];}tbp_event;
typedef struct{tbp_event e[TBP_MAX_EVENTS];size_t n;}tbp_calendar;
int tbp_calendar_add(tbp_calendar *c,int64_t minute,const char *currency,const char *title); /* sorted, no duplicates */
void tbp_calendar_news(const tbp_calendar *c,int64_t origin,double out[TBP_NEWS]);
/* 1 when a release lies in [now-after, now+before] minutes. */
int tbp_calendar_blackout(const tbp_calendar *c,int64_t now,int before,int after);
int tbp_calendar_load_csv(tbp_calendar *c,const char *path);
/* ForexFactory weekly JSON; keeps high-impact EUR and USD. Returns how many rows
 * of any currency are dated within 8 days of now, or -1 on an unreadable body or
 * release date. Anything below 1 must be treated as "calendar unknown". */
int tbp_calendar_load_json(tbp_calendar *c,const char *text,int64_t now);
int64_t tbp_days_from_civil(int y,int m,int d);

/* ---- public market data ---- */
/* Closed candles only; returns their number, or -1 on an unexpected body. */
int tbp_parse_klines(const char *body,uint64_t now_ms,tb_bar *out,int max);
int tbp_parse_quote(const char *body,double *bid,double *ask);

/* ---- features ---- */
typedef struct{uint64_t bucket,count;double h,l,c,prev_c,fast,slow,gain,loss,closes[20],highs[21],lows[21];int open,has_diff;unsigned minutes;}tbp_frame;
typedef struct{
 tb_cal_observer observer;
 tb_open_interval *sessions;size_t n_sessions;
 double *returns;size_t n,total;double last_close;uint64_t last_t;
 /* missing in-session minutes, at most max_fill in a row, are carried forward flat */
 uint64_t max_fill,filled,last_fill;
 tbp_frame frame[3]; /* 5, 60 and 240 minutes */
}tbp_state;
typedef struct{
 uint64_t origin;double forecast,average_bps,close;int fifth,high,trend,band;int side; /* band_dip entry */
}tbp_signal;
/* FX week: Sunday 17:00 to Friday 17:00 New York, in UTC epoch minutes. */
size_t tbp_fx_sessions(uint64_t first,uint64_t last,tb_open_interval *out,size_t max);
int tbp_state_init(tbp_state *s,uint64_t first_minute,uint64_t last_minute);
void tbp_state_free(tbp_state *s);
int tbp_in_session(const tbp_state *s,uint64_t t);
/* Bars are M1 with t = close time in epoch minutes, strictly increasing.
 * Returns 1 when *out holds a decision origin, 0 otherwise, -1 on a rejected bar. */
int tbp_state_push(tbp_state *s,const tbp_model *m,const tbp_calendar *c,tb_bar bar,tbp_signal *out);

/* ---- simulated orders ---- */
typedef struct{
 double target_mid,target_high,max_spread_bps,max_daily_loss_bps,fee_bps,replay_spread_bps;
 int hold_minutes,blackout_before,blackout_after,max_trades_day,max_gap_fill;
}tbp_config;
typedef struct{
 int open,side,high;uint64_t since,last_seen;double entry,stop,target;
 int64_t day;int trades_today;double pnl_today,pnl_total;unsigned closed;
 int fd,journaled,failed; /* failed: a record could not be stored; stop the bot */
}tbp_engine;
tbp_config tbp_default_config(void);
int tbp_config_load(tbp_config *c,const char *path);
/* Replays the journal into *e, then appends to it. NULL path keeps nothing. */
int tbp_engine_open(tbp_engine *e,const char *journal_path);
void tbp_engine_close(tbp_engine *e);
/* Returns NULL when an entry is allowed, else the reason. */
const char *tbp_entry_block(const tbp_engine *e,const tbp_config *c,const tbp_calendar *cal,const tbp_signal *s,uint64_t now,double bid,double ask);
int tbp_enter(tbp_engine *e,const tbp_config *c,const tbp_signal *s,uint64_t now,double bid,double ask);
/* Closes at a known price, e.g. the last one before the market closed. */
int tbp_flatten(tbp_engine *e,const tbp_config *c,uint64_t now,double price,const char *why);
/* Quote-driven exit (live). Returns 1 when the position was closed. */
int tbp_on_quote(tbp_engine *e,const tbp_config *c,uint64_t now,double bid,double ask,int force);
/* Bar-driven exit (replay and catch-up after a restart): the stop is taken first. */
int tbp_on_bar(tbp_engine *e,const tbp_config *c,tb_bar bar,int last);
#endif
