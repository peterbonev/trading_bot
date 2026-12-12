#ifndef TB_CALENDAR_OBSERVATION_H
#define TB_CALENDAR_OBSERVATION_H
#include "trading_bot/calendar_indicators.h"
#include "trading_bot/ratio_wire.h"
#define TB_CAL_RATIO_VERSION 2u
#define TB_CAL_RATIO_BYTES (TB_RATIO_WIRE_BYTES+160u)
/* Base fields retain layout, but version 2 is rejected by legacy consumers. */
typedef struct {
 tb_ratio_packet ratios;
 uint64_t calendar_id,dependency_start,run_minutes,closures,resets,reopened,closed_minutes;
 double closure_jump_bps;
 uint64_t count[TB_FRAMES],elapsed[TB_FRAMES];
} tb_cal_packet;
typedef struct {
 tb_calendar_book calendar;tb_bar ring[TB_OBS_CAP];unsigned next,count;
 uint64_t dependency_start,reopened,closed_minutes;double closure_jump_bps;
} tb_cal_observer;
int tb_cal_observer_init(tb_cal_observer *o,const tb_open_interval *sessions,size_t n,uint64_t start,uint64_t end,uint64_t id);
int tb_cal_observer_push(tb_cal_observer *o,tb_bar bar,uint64_t asof);
/* Same-origin features; never outputs a legacy-compatible ratio packet. */
int tb_cal_observer_packet(const tb_cal_observer *o,unsigned min,tb_cal_packet *out);
/* Exact-size canonical LE binary64 format TBRATIO2. Nonaliasing buffers. */
int tb_cal_pack(const tb_cal_packet *p,unsigned char *out,size_t n);
int tb_cal_unpack(const unsigned char *in,size_t n,tb_cal_packet *out);
#endif
