#include "trading_bot/cross_instrument.h"

#include <math.h>
#include <string.h>

_Static_assert(TB_CROSS_INSTRUMENT_ABI == 1u &&
               TB_CROSS_MAX_OBS == TB_STATS_MAX_OBS,
               "cross-instrument ABI");

static int price_ok(double value) {
  return isfinite(value) && value >= 1e-100 && value <= 1e100;
}

static int frame_ok(unsigned minutes) {
  switch (minutes) {
    case 1u:
    case 5u:
    case 15u:
    case 30u:
    case 60u:
    case 240u:
      return 1;
    default:
      return 0;
  }
}

static double canonical_zero(double value) {
  return value == 0.0 ? 0.0 : value;
}

static int policy_ok(const tb_cross_policy *policy) {
  return policy && policy->asof && policy->valid_until > policy->asof &&
         policy->step && policy->lookback_bars >= 1u &&
         policy->lookback_bars <= TB_CROSS_MAX_OBS - 1u &&
         policy->cointegration_lags <= TB_STATS_MAX_ADF_LAGS &&
         isfinite(policy->critical_z) &&
         policy->critical_z > 0.0 && policy->critical_z <= 10.0 &&
         isfinite(policy->critical_t) && policy->critical_t < 0.0 &&
         isfinite(policy->contradiction_limit) &&
         policy->contradiction_limit > 0.0 &&
         policy->contradiction_limit <= 1.0;
}

static int series_ok(const tb_cross_series *series, uint64_t asof) {
  if (!series || !series->broker_id || !series->instrument_id ||
      !frame_ok(series->timeframe_minutes) ||
      series->price_kind < TB_CROSS_PRICE_BID ||
      series->price_kind > TB_CROSS_PRICE_TRADE ||
      !price_ok(series->reference_price) || !series->at ||
      !series->price || series->n < 1u ||
      series->n > TB_CROSS_MAX_OBS) return 0;
  for (size_t i = 0; i < series->n; i++) {
    if (!series->at[i] || series->at[i] > asof ||
        !price_ok(series->price[i])) return 0;
    if (i && series->at[i] <= series->at[i - 1u]) return 0;
  }
  return 1;
}

static int find_price(const uint64_t *at, const double *price, size_t n,
                      uint64_t target, double *out) {
  size_t lo = 0, hi = n;
  while (lo < hi) {
    size_t mid = lo + (hi - lo) / 2u;
    if (at[mid] < target) lo = mid + 1u;
    else hi = mid;
  }
  if (lo >= n || at[lo] != target) return 0;
  if (out) *out = price[lo];
  return 1;
}

static int normalized_log_ratio(double price_a, double price_b,
                                double reference_a, double reference_b,
                                double *ratio_out, double *log_out) {
  double norm_a = price_a / reference_a;
  double norm_b = price_b / reference_b;
  if (!isfinite(norm_a) || !(norm_a > 0.0) ||
      !isfinite(norm_b) || !(norm_b > 0.0)) return 0;
  double ratio = norm_a / norm_b;
  double log_ratio = 0.0;
  if (isfinite(ratio) && ratio > 0.0) {
    log_ratio = log(ratio);
  } else {
    double log_a = log(norm_a), log_b = log(norm_b);
    if (!isfinite(log_a) || !isfinite(log_b)) return 0;
    log_ratio = log_a - log_b;
    ratio = exp(log_ratio);
  }
  if (!isfinite(log_ratio)) return 0;
  if (ratio_out) *ratio_out = ratio;
  if (log_out) *log_out = log_ratio;
  return 1;
}

static int relative_log_ratio(double price_a, double price_b,
                              double base_a, double base_b, double *out) {
  double rel_a = price_a / base_a;
  double rel_b = price_b / base_b;
  if (!isfinite(rel_a) || !(rel_a > 0.0) ||
      !isfinite(rel_b) || !(rel_b > 0.0)) return 0;
  double ratio = rel_a / rel_b;
  double value = 0.0;
  if (isfinite(ratio) && ratio > 0.0) {
    value = log(ratio);
  } else {
    double log_a = log(rel_a), log_b = log(rel_b);
    if (!isfinite(log_a) || !isfinite(log_b)) return 0;
    value = log_a - log_b;
  }
  if (!isfinite(value)) return 0;
  *out = value;
  return 1;
}

int tb_cross_pair_evaluate(const tb_cross_series *a, const tb_cross_series *b,
                           const tb_cross_policy *policy,
                           tb_cross_result *out) {
  if (!out) return 0;
  memset(out, 0, sizeof *out);
  if (!policy_ok(policy) || !series_ok(a, policy->asof) ||
      !series_ok(b, policy->asof)) return 0;
  if (a->broker_id != b->broker_id ||
      a->instrument_id == b->instrument_id ||
      a->timeframe_minutes != b->timeframe_minutes ||
      a->price_kind != b->price_kind) return 0;

  uint64_t m_at[TB_CROSS_MAX_OBS];
  double m_a[TB_CROSS_MAX_OBS], m_b[TB_CROSS_MAX_OBS];
  size_t i = 0, j = 0, matched = 0;
  double last_raw_a = 0.0, last_raw_b = 0.0;
  while (i < a->n && j < b->n) {
    if (a->at[i] == b->at[j]) {
      if (matched >= TB_CROSS_MAX_OBS) return 0;
      m_at[matched] = a->at[i];
      m_a[matched] = a->price[i];
      m_b[matched] = b->price[j];
      last_raw_a = a->price[i];
      last_raw_b = b->price[j];
      matched++;
      i++;
      j++;
    } else if (a->at[i] < b->at[j]) {
      i++;
    } else {
      j++;
    }
  }

  out->broker_id = a->broker_id;
  out->instrument_a = a->instrument_id;
  out->instrument_b = b->instrument_id;
  out->timeframe_minutes = a->timeframe_minutes;
  out->price_kind = a->price_kind;
  out->matched_observations = matched;
  out->unmatched_a = a->n - matched;
  out->unmatched_b = b->n - matched;
  if (!matched) {
    out->reason = TB_CROSS_REASON_NO_COMMON_TIMESTAMPS;
    return 1;
  }

  uint64_t origin = m_at[matched - 1u];
  if (policy->asof - origin > policy->max_staleness) {
    memset(out, 0, sizeof *out);
    return 0;
  }
  if (!tb_volatility_context_active(&a->volatility, origin) ||
      !tb_volatility_context_active(&b->volatility, origin) ||
      a->volatility.at != origin || b->volatility.at != origin ||
      a->volatility.step != policy->step ||
      b->volatility.step != policy->step) {
    memset(out, 0, sizeof *out);
    return 0;
  }
  uint64_t valid_until = policy->valid_until;
  if (a->volatility.valid_until < valid_until)
    valid_until = a->volatility.valid_until;
  if (b->volatility.valid_until < valid_until)
    valid_until = b->volatility.valid_until;
  if (valid_until <= policy->asof) {
    memset(out, 0, sizeof *out);
    return 0;
  }

  out->origin = origin;
  out->valid_from = origin;
  out->valid_until = valid_until;
  out->aligned_consecutive = 1u;
  for (size_t k = 1u; k < matched; k++) {
    if (m_at[k] - m_at[k - 1u] != policy->step) {
      out->aligned_consecutive = 0u;
      break;
    }
  }
  out->synchronized_latest = a->at[a->n - 1u] == origin &&
                             b->at[b->n - 1u] == origin;
  out->volatility_regime_a = a->volatility.regime;
  out->volatility_regime_b = b->volatility.regime;

  double normalized_ratio = 0.0, log_ratio = 0.0;
  if (!normalized_log_ratio(last_raw_a, last_raw_b,
                            a->reference_price, b->reference_price,
                            &normalized_ratio, &log_ratio)) {
    memset(out, 0, sizeof *out);
    return 0;
  }
  double norm_a = last_raw_a / a->reference_price;
  double norm_b = last_raw_b / b->reference_price;
  double raw_ratio = last_raw_a / last_raw_b;
  if (!isfinite(norm_a) || !isfinite(norm_b) || !(norm_a > 0.0) ||
      !(norm_b > 0.0) || !isfinite(normalized_ratio) ||
      !(normalized_ratio > 0.0) || !isfinite(raw_ratio) ||
      !isfinite(log_ratio)) {
    memset(out, 0, sizeof *out);
    return 0;
  }
  out->available = 1u;
  out->normalized_price_a = norm_a;
  out->normalized_price_b = norm_b;
  out->normalized_price_ratio = normalized_ratio;
  out->log_normalized_price_ratio = canonical_zero(log_ratio);
  out->raw_price_ratio = raw_ratio;

  if (origin > policy->step) {
    uint64_t previous = origin - policy->step;
    double pa_prev = 0.0, pb_prev = 0.0;
    if (find_price(a->at, a->price, a->n, previous, &pa_prev) &&
        find_price(b->at, b->price, b->n, previous, &pb_prev)) {
      double ra = log(last_raw_a / pa_prev);
      double rb = log(last_raw_b / pb_prev);
      double nra = ra / a->volatility.ewma_volatility;
      double nrb = rb / b->volatility.ewma_volatility;
      if (isfinite(ra) && isfinite(rb) && isfinite(nra) && isfinite(nrb)) {
        out->return_a = canonical_zero(ra);
        out->return_b = canonical_zero(rb);
        out->normalized_return_a = canonical_zero(nra);
        out->normalized_return_b = canonical_zero(nrb);
        out->returns_available = 1u;
      } else {
        out->reason |= TB_CROSS_REASON_NUMERIC_FAILURE;
      }
    } else {
      out->reason |= TB_CROSS_REASON_PREVIOUS_MISSING;
    }
  } else {
    out->reason |= TB_CROSS_REASON_PREVIOUS_MISSING;
  }

  unsigned lookback = policy->lookback_bars;
  if ((uint64_t)lookback <= origin / policy->step) {
    uint64_t target = origin - (uint64_t)lookback * policy->step;
    double pa_lb = 0.0, pb_lb = 0.0;
    if (find_price(a->at, a->price, a->n, target, &pa_lb) &&
        find_price(b->at, b->price, b->n, target, &pb_lb)) {
      double ma = log(last_raw_a / pa_lb) /
                  (a->volatility.ewma_volatility * sqrt((double)lookback));
      double mb = log(last_raw_b / pb_lb) /
                  (b->volatility.ewma_volatility * sqrt((double)lookback));
      double relative = ma - mb;
      if (isfinite(ma) && isfinite(mb) && isfinite(relative)) {
        out->momentum_a = canonical_zero(ma);
        out->momentum_b = canonical_zero(mb);
        out->relative_momentum = canonical_zero(relative);
        out->momentum_available = 1u;
      } else {
        out->reason |= TB_CROSS_REASON_NUMERIC_FAILURE;
      }
    } else {
      out->reason |= TB_CROSS_REASON_MOMENTUM_LOOKBACK_MISSING;
    }
  } else {
    out->reason |= TB_CROSS_REASON_MOMENTUM_LOOKBACK_MISSING;
  }

  if (matched >= TB_STATS_MIN_CORRELATION_OBS) {
    if (out->aligned_consecutive) {
      double base_log = 0.0;
      int ok = normalized_log_ratio(m_a[0], m_b[0], a->reference_price,
                                    b->reference_price, NULL, &base_log);
      double sum = 0.0;
      if (ok) {
        for (size_t k = 0; k < matched; k++) {
          double value = 0.0;
          if (!relative_log_ratio(m_a[k], m_b[k], m_a[0], m_b[0], &value)) {
            ok = 0;
            break;
          }
          sum += value;
        }
      }
      double mean_delta = ok ? sum / (double)matched : 0.0;
      double squares = 0.0;
      if (ok) {
        for (size_t k = 0; k < matched; k++) {
          double value = 0.0;
          if (!relative_log_ratio(m_a[k], m_b[k], m_a[0], m_b[0], &value)) {
            ok = 0;
            break;
          }
          double delta = value - mean_delta;
          squares += delta * delta;
        }
      }
      double sd = ok ? sqrt(squares / (double)(matched - 1u)) : 0.0;
      double mean = base_log + mean_delta;
      if (!ok || !isfinite(mean) || !isfinite(mean_delta) || !isfinite(sd)) {
        out->reason |= TB_CROSS_REASON_NUMERIC_FAILURE;
      } else if (!(sd > 0.0)) {
        out->reason |= TB_CROSS_REASON_ZERO_RATIO_VARIANCE;
      } else {
        double last = 0.0;
        int last_ok = relative_log_ratio(m_a[matched - 1u],
                                         m_b[matched - 1u],
                                         m_a[0], m_b[0], &last);
        double divergence = last_ok ? (last - mean_delta) / sd : 0.0;
        if (last_ok && isfinite(last) && isfinite(divergence)) {
          out->ratio_mean = canonical_zero(mean);
          out->ratio_sd = sd;
          out->volatility_scaled_divergence = canonical_zero(divergence);
          out->divergence_available = 1u;
        } else {
          out->reason |= TB_CROSS_REASON_NUMERIC_FAILURE;
        }
      }
    } else {
      out->reason |= TB_CROSS_REASON_ALIGNED_GAP;
    }
  } else {
    out->reason |= TB_CROSS_REASON_RATIO_INSUFFICIENT;
  }

  if (matched >= TB_STATS_MIN_CORRELATION_OBS) {
    if (out->aligned_consecutive) {
      int ok = tb_correlation_evaluate(m_at, m_a, m_b, matched,
                                       policy->asof, policy->step,
                                       policy->critical_z, &out->correlation);
      if (!ok) memset(&out->correlation, 0, sizeof out->correlation);
      if (!ok || !out->correlation.available)
        out->reason |= TB_CROSS_REASON_CORRELATION_UNAVAILABLE;
    } else {
      out->reason |= TB_CROSS_REASON_ALIGNED_GAP;
    }
  } else {
    out->reason |= TB_CROSS_REASON_CORRELATION_INSUFFICIENT;
  }

  if (matched >= TB_STATS_MIN_COINTEGRATION_OBS) {
    if (out->aligned_consecutive) {
      int ok = tb_cointegration_evaluate(m_at, m_a, m_b, matched,
                                         policy->asof, policy->step,
                                         policy->cointegration_lags,
                                         policy->critical_t,
                                         &out->cointegration);
      if (!ok) memset(&out->cointegration, 0, sizeof out->cointegration);
      if (!ok || !out->cointegration.available) {
        out->reason |= TB_CROSS_REASON_COINTEGRATION_UNAVAILABLE;
      } else if (out->cointegration.cointegrated &&
                 out->cointegration.residual_sd > 0.0 &&
                 isfinite(out->cointegration.spread_z)) {
        double value = -out->cointegration.spread_z;
        if (isfinite(value)) {
          out->mean_reversion_available = 1u;
          out->mean_reversion_z = canonical_zero(value);
        } else {
          out->reason |= TB_CROSS_REASON_NUMERIC_FAILURE;
        }
      }
    } else {
      out->reason |= TB_CROSS_REASON_ALIGNED_GAP;
    }
  } else {
    out->reason |= TB_CROSS_REASON_COINTEGRATION_INSUFFICIENT;
  }

  if (out->returns_available && out->divergence_available) {
    double a_value = fmax(-3.0, fmin(3.0, out->normalized_return_a));
    double b_value = fmax(-3.0, fmin(3.0, out->normalized_return_b));
    double directional = 0.0;
    if ((a_value > 0.0 && b_value < 0.0) ||
        (a_value < 0.0 && b_value > 0.0)) {
      directional = fmin(fabs(a_value), fabs(b_value)) / 3.0;
    }
    double ratio_component = fmin(1.0,
      fabs(out->volatility_scaled_divergence) / 3.0);
    double score = fmax(directional, ratio_component);
    if (score < 0.0) score = 0.0;
    if (score > 1.0) score = 1.0;
    if (!isfinite(score)) {
      out->reason |= TB_CROSS_REASON_NUMERIC_FAILURE;
    } else {
      out->contradiction_available = 1u;
      out->contradiction_score = canonical_zero(score);
      out->contradiction = score >= policy->contradiction_limit;
    }
  }
  return 1;
}
