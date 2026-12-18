#ifndef TB_BEHAVIOR_BENCHMARK_H
#define TB_BEHAVIOR_BENCHMARK_H
#include <stddef.h>
#include <stdint.h>
#define TB_MB_FRAMES 6u
#define TB_MB_WIDTH 55u
#define TB_MB_KNOTS 4u
#define TB_MB_ABI 1u
#define TB_MB_BYTES (200u+TB_MB_KNOTS*8008u)
/* Forecasts are causal, in raw ratio units; price is log-return bps from
 * reference price, not from eventual fill. No prediction of the phase field. */
typedef struct {double low,mid,high;} tb_mb_interval;
typedef struct {
 uint64_t trading_minutes,wall_minutes,mask[TB_MB_FRAMES];
 tb_mb_interval price,ratio[TB_MB_FRAMES][TB_MB_WIDTH];
} tb_mb_knot;
typedef struct {
 uint64_t capture_id,source_id,instrument_id,generation,fit_end,origin,created_ms,horizon,ratio_version,calendar_id;
 unsigned char entry_digest[32];double reference;
 tb_mb_knot knot[TB_MB_KNOTS];
} tb_mb_forecast;
typedef struct {
 uint64_t node_id,position_id,initial_revision,opened_ms,deadline_ms,side; /* 1 long, 2 short */
 double entry,sl,tp;
} tb_mb_binding;
typedef struct {tb_mb_forecast forecast;tb_mb_binding binding;} tb_mb_benchmark;
/* Caller authenticates pre-entry forecast, original wire digest, reconciled
 * fill and unattached node membership. No forecast generation or node writes.
 * Distinct buffers; failures leave outputs unchanged. */
int tb_mb_forecast_valid(const tb_mb_forecast *f);
int tb_mb_seal(const tb_mb_forecast *f,const tb_mb_binding *b,tb_mb_benchmark *out);
int tb_mb_pack(const tb_mb_benchmark *b,unsigned char *out,size_t n);
int tb_mb_unpack(const unsigned char *in,size_t n,tb_mb_benchmark *out);
/* Match identity and immutable position facts, not amended protection. */
int tb_mb_matches(const tb_mb_benchmark *b,uint64_t node,uint64_t position,uint64_t revision,uint64_t source,uint64_t instrument,uint64_t opened,uint64_t deadline,unsigned side,double entry);
#endif
