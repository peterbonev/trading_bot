#ifndef TB_CROSS_INSTRUMENT_H
#define TB_CROSS_INSTRUMENT_H

#include <stddef.h>
#include <stdint.h>

#include "trading_bot/causal_statistics.h"
#include "trading_bot/volatility_normalization.h"

/* M02.10 causal cross-instrument ratios, divergence, correlation,
 * cointegration policy, mean reversion and contradiction evidence.
 * Research/evidence only; no order, sizing or execution authority. */
#define TB_CROSS_INSTRUMENT_ABI 1u
#define TB_CROSS_MAX_OBS 2048u

enum {
  TB_CROSS_PRICE_BID = 1u,
  TB_CROSS_PRICE_ASK = 2u,
  TB_CROSS_PRICE_MID = 3u,
  TB_CROSS_PRICE_TRADE = 4u
};

enum {
  TB_CROSS_REASON_NONE = 0,
  TB_CROSS_REASON_NO_COMMON_TIMESTAMPS = 1u << 0,
  TB_CROSS_REASON_CORRELATION_INSUFFICIENT = 1u << 1,
  TB_CROSS_REASON_COINTEGRATION_INSUFFICIENT = 1u << 2,
  TB_CROSS_REASON_RATIO_INSUFFICIENT = 1u << 3,
  TB_CROSS_REASON_PREVIOUS_MISSING = 1u << 4,
  TB_CROSS_REASON_MOMENTUM_LOOKBACK_MISSING = 1u << 5,
  TB_CROSS_REASON_ALIGNED_GAP = 1u << 6,
  TB_CROSS_REASON_ZERO_RATIO_VARIANCE = 1u << 7,
  TB_CROSS_REASON_NUMERIC_FAILURE = 1u << 8,
  TB_CROSS_REASON_CORRELATION_UNAVAILABLE = 1u << 9,
  TB_CROSS_REASON_COINTEGRATION_UNAVAILABLE = 1u << 10
};

/* One independently observed instrument series plus its own M02.9 volatility
 * context and caller-locked broker-specific normalization base. Timestamps
 * remain independent across series and are joined only by exact equality. */
typedef struct {
  uint64_t broker_id;
  uint64_t instrument_id;
  unsigned timeframe_minutes; /* 1, 5, 15, 30, 60 or 240 */
  unsigned price_kind;        /* TB_CROSS_PRICE_BID/ASK/MID/TRADE */
  double reference_price;     /* >0 broker/instrument normalization base */
  const uint64_t *at;         /* strictly increasing, same unit as policy.step */
  const double *price;        /* finite positive observed prices, 1..2048 */
  size_t n;
  tb_volatility_context volatility;
} tb_cross_series;

typedef struct {
  uint64_t asof;               /* >= common origin and within max_staleness */
  uint64_t max_staleness;
  uint64_t valid_until;        /* caller expiry, strictly after asof */
  uint64_t step;               /* positive spacing in the shared time unit */
  unsigned lookback_bars;      /* 1..TB_CROSS_MAX_OBS-1 for momentum */
  unsigned cointegration_lags; /* 0..TB_STATS_MAX_ADF_LAGS */
  double critical_z;           /* (0,10] caller-locked Fisher critical value */
  double critical_t;           /* <0 caller-locked ADF critical value */
  double contradiction_limit;  /* (0,1] threshold for contradiction flag */
} tb_cross_policy;

typedef struct {
  unsigned available;           /* synchronized price-ratio snapshot exists */
  unsigned reason;              /* TB_CROSS_REASON_* bits */
  uint64_t broker_id;
  uint64_t instrument_a;
  uint64_t instrument_b;
  unsigned timeframe_minutes;
  unsigned price_kind;
  uint64_t origin;              /* latest exact common timestamp */
  uint64_t valid_from;          /* equals origin */
  uint64_t valid_until;         /* policy and both volatility expiry minimum */
  size_t matched_observations;
  size_t unmatched_a;
  size_t unmatched_b;
  unsigned aligned_consecutive; /* all matched timestamps differ by exactly step */
  unsigned synchronized_latest; /* both raw series end at origin */
  unsigned volatility_regime_a;
  unsigned volatility_regime_b;
  unsigned returns_available;
  unsigned momentum_available;
  unsigned divergence_available;
  unsigned mean_reversion_available;
  unsigned contradiction_available;
  unsigned contradiction;
  double normalized_price_a;    /* price_a / reference_price_a at origin */
  double normalized_price_b;
  double normalized_price_ratio; /* normalized_price_a / normalized_price_b */
  double log_normalized_price_ratio;
  double raw_price_ratio;       /* same-broker diagnostic, not an executable spread */
  double return_a;              /* one-step log return at origin */
  double return_b;
  double normalized_return_a;   /* return_a / ewma_volatility_a */
  double normalized_return_b;
  double momentum_a;            /* lookback log return / (vol * sqrt(n)) */
  double momentum_b;
  double relative_momentum;     /* momentum_a - momentum_b */
  double ratio_mean;            /* mean of aligned log normalized ratios */
  double ratio_sd;              /* sample standard deviation of that series */
  double volatility_scaled_divergence; /* latest log ratio z-score */
  double mean_reversion_z;      /* -cointegration.spread_z when policy passes */
  double contradiction_score;   /* [0,1] max(directional conflict, |diff|/3) */
  tb_correlation_result correlation;
  tb_cointegration_result cointegration;
} tb_cross_result;

/* Evaluate a same-broker, same-timeframe, same-price-kind cross-instrument
 * pair. Different broker IDs, zero identities, identical instruments, invalid
 * policy/inputs, future bars or stale common origins return 0 with cleared
 * output. Timestamps are joined by exact equality; no interpolation or index
 * alignment occurs. Missing common timestamps return 1 with available=0 and
 * NO_COMMON_TIMESTAMPS. Metrics requiring consecutive synchronized samples
 * remain explicitly unavailable when aligned gaps exist. Correlation and
 * cointegration reuse M02.8 under caller-locked critical values. */
int tb_cross_pair_evaluate(const tb_cross_series *a, const tb_cross_series *b,
                           const tb_cross_policy *policy,
                           tb_cross_result *out);

#endif
