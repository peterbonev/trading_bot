#ifndef TB_VOLATILITY_NORMALIZATION_H
#define TB_VOLATILITY_NORMALIZATION_H

#include <stddef.h>
#include <stdint.h>

#include "trading_bot/indicators.h"

/* M02.9 causal volatility normalization, structural proximity and
 * volatility-regime equivalence. Research/evidence only; no order, sizing or
 * execution authority. */
#define TB_VOL_NORM_ABI 1u
#define TB_VOL_NORM_MAX_OBS 512u
#define TB_VOL_NORM_MAX_FEATURES 16u

enum {
  TB_VOL_NORM_REASON_NONE = 0,
  TB_VOL_NORM_REASON_LOW_VOLATILITY = 1u << 0,
  TB_VOL_NORM_REASON_INSUFFICIENT_WARMUP = 1u << 1
};

enum {
  TB_VOL_REGIME_LOW = 0,
  TB_VOL_REGIME_NORMAL = 1,
  TB_VOL_REGIME_HIGH = 2,
  TB_VOL_REGIME_UNAVAILABLE = 3
};

typedef struct {
  unsigned atr_period;        /* 2..200 true-range observations */
  unsigned min_ewma_returns;  /* 2..TB_VOL_NORM_MAX_OBS-1 contiguous returns */
  double ewma_decay;          /* [0.5, 0.999] */
  double critical_z;          /* (0, 3]; caller-locked uncertainty multiplier */
  double regime_cut_low;      /* 0 < low < high <= 10, relative-ATR cuts */
  double regime_cut_high;
} tb_vol_norm_policy;

typedef struct {
  const tb_bar *bars;      /* completed consecutive bars, oldest first */
  size_t n;                /* 2..TB_VOL_NORM_MAX_OBS */
  uint64_t asof;           /* evaluation time, >= last bar close */
  uint64_t step;           /* expected bar-close spacing */
  uint64_t max_staleness;  /* maximum asof - last bar close */
  uint64_t valid_until;    /* caller-declared exclusive expiry; > asof */
  tb_vol_norm_policy policy;
} tb_vol_norm_request;

typedef struct {
  unsigned available;      /* 1 only with both ATR and EWMA volatility */
  unsigned reason;         /* TB_VOL_NORM_REASON_* bits */
  unsigned regime;         /* TB_VOL_REGIME_* */
  uint64_t valid_from;     /* last accepted bar close */
  uint64_t valid_until;    /* request valid_until */
  uint64_t at;             /* last accepted bar close */
  uint64_t step;
  uint64_t max_staleness;
  double critical_z;
  double atr;              /* Wilder ATR over atr_period+ causal bars */
  double atr_relative;     /* atr / latest close */
  double ewma_variance;    /* per-bar EWMA variance of log returns */
  double ewma_volatility;  /* per-bar EWMA standard deviation */
  double atr_relative_se;  /* 1/sqrt(2*(atr_period-1)) approximation */
  double ewma_relative_se; /* 1/sqrt(2*effective_returns) approximation */
  double ewma_effective_returns;
} tb_volatility_context;

/* Relative uncertainty is computed by rescaling the positive volatility
 * denominator by (1 +/- critical_z * relative_se). It is a deterministic
 * approximation, not a calibrated probability interval. */
typedef struct {
  double value;
  double interval_low;
  double interval_high;
  double relative_half_width;
} tb_normalized_value;

typedef struct {
  double rms;
  double axis_max;
  unsigned within;
} tb_structural_proximity;

typedef struct {
  unsigned regime;         /* TB_VOL_REGIME_LOW/NORMAL/HIGH */
  unsigned feature_count;  /* 1..TB_VOL_NORM_MAX_FEATURES */
  double feature[TB_VOL_NORM_MAX_FEATURES]; /* dimensionless normalized axes */
  uint64_t valid_from;
  uint64_t valid_until;
} tb_vol_normalized_pattern;

/* Policy validation also requires critical_z times either relative standard
 * error to remain strictly below 1, so denominator uncertainty cannot invert. */
int tb_vol_norm_policy_valid(const tb_vol_norm_policy *policy);

/* Evaluate causal volatility over completed, strictly consecutive bars.
 * Invalid policy, structure, non-finite/out-of-range prices, future bars, gaps
 * or stale observations return 0 with cleared output. Insufficient warm-up or
 * zero volatility returns 1 with available=0 and an explicit reason. */
int tb_volatility_context_evaluate(const tb_vol_norm_request *request,
                                   tb_volatility_context *out);

/* True only for an available context whose [valid_from, valid_until) interval
 * covers asof and whose observation age is within max_staleness. */
int tb_volatility_context_active(const tb_volatility_context *context,
                                 uint64_t asof);

/* (close - level) / ATR with denominator uncertainty interval. */
int tb_vol_normalize_atr_distance(const tb_volatility_context *context,
                                  double close, double level,
                                  tb_normalized_value *out);

/* log(current_close/past_close) / (ewma_volatility*sqrt(elapsed_bars)).
 * past_at must align exactly elapsed_bars * context->step before context->at. */
int tb_vol_normalize_ewma_momentum(const tb_volatility_context *context,
                                   double past_close, uint64_t past_at,
                                   double current_close, unsigned elapsed_bars,
                                   tb_normalized_value *out);

/* (current_ma - prior_ma) / ATR with denominator uncertainty interval. */
int tb_vol_normalize_trend(const tb_volatility_context *context,
                           double current_ma, double prior_ma,
                           tb_normalized_value *out);

/* Weighted RMS and unweighted maximum-axis distance over normalized features.
 * n is 1..TB_VOL_NORM_MAX_FEATURES; all weights must be finite and positive. */
int tb_structural_proximity_evaluate(const double *candidate,
                                     const double *reference,
                                     const double *weights, size_t n,
                                     double rms_radius, double axis_limit,
                                     tb_structural_proximity *out);

/* A pattern is structurally valid only with a known regime, 1..16 finite
 * dimensionless features, canonical +0.0 unused slots and a non-empty validity
 * interval. */
int tb_vol_normalized_pattern_validate(const tb_vol_normalized_pattern *pattern);

/* Volatility-regime equivalence requires the same regime, feature count and
 * every normalized feature within tolerance. Absolute price, volatility and
 * validity dates are intentionally excluded from equivalence. */
int tb_vol_normalized_pattern_equivalent(const tb_vol_normalized_pattern *a,
                                         const tb_vol_normalized_pattern *b,
                                         double tolerance);

#endif
