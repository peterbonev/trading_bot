#include "trading_bot/volatility_normalization.h"

#include <math.h>
#include <string.h>

_Static_assert(TB_VOL_NORM_ABI == 1u && TB_VOL_NORM_MAX_FEATURES == 16u,
               "volatility normalization ABI");

static int price_ok(double value) {
  return isfinite(value) && value >= 1e-100 && value <= 1e100;
}

static int bar_ok(const tb_bar *bar) {
  return bar && bar->t && price_ok(bar->o) && price_ok(bar->h) &&
         price_ok(bar->l) && price_ok(bar->c) &&
         bar->l <= fmin(bar->o, bar->c) && bar->h >= fmax(bar->o, bar->c);
}

static double true_range(double prior_close, const tb_bar *bar) {
  return fmax(bar->h - bar->l,
              fmax(fabs(bar->h - prior_close), fabs(bar->l - prior_close)));
}

static void canonical_zero(double *value) {
  if (*value == 0.0) *value = 0.0;
}

static int uncertainty_terms(double decay, unsigned atr_period,
                             double *atr_se, double *ewma_se,
                             double *effective) {
  if (!atr_se || !ewma_se || !effective || !isfinite(decay) ||
      !(decay >= 0.5 && decay <= 0.999) || atr_period < 2u ||
      atr_period > 200u) return 0;
  double eff = (1.0 + decay) / (1.0 - decay);
  double a = 1.0 / sqrt(2.0 * (double)(atr_period - 1u));
  double e = 1.0 / sqrt(2.0 * eff);
  if (!isfinite(eff) || !(eff > 0.0) || !isfinite(a) || !(a > 0.0) ||
      !isfinite(e) || !(e > 0.0)) return 0;
  *atr_se = a;
  *ewma_se = e;
  *effective = eff;
  return 1;
}

int tb_vol_norm_policy_valid(const tb_vol_norm_policy *policy) {
  if (!policy || policy->atr_period < 2u || policy->atr_period > 200u ||
      policy->min_ewma_returns < 2u ||
      policy->min_ewma_returns > TB_VOL_NORM_MAX_OBS - 1u ||
      !isfinite(policy->ewma_decay) ||
      !(policy->ewma_decay >= 0.5 && policy->ewma_decay <= 0.999) ||
      !isfinite(policy->critical_z) ||
      !(policy->critical_z > 0.0 && policy->critical_z <= 3.0) ||
      !isfinite(policy->regime_cut_low) ||
      !isfinite(policy->regime_cut_high) ||
      !(policy->regime_cut_low > 0.0) ||
      !(policy->regime_cut_low < policy->regime_cut_high) ||
      !(policy->regime_cut_high <= 10.0)) return 0;
  double atr_se = 0.0, ewma_se = 0.0, effective = 0.0;
  if (!uncertainty_terms(policy->ewma_decay, policy->atr_period,
                         &atr_se, &ewma_se, &effective)) return 0;
  return policy->critical_z * atr_se < 1.0 &&
         policy->critical_z * ewma_se < 1.0;
}

int tb_volatility_context_evaluate(const tb_vol_norm_request *request,
                                   tb_volatility_context *out) {
  if (!out) return 0;
  memset(out, 0, sizeof *out);
  if (!request || !request->bars || request->n < 2u ||
      request->n > TB_VOL_NORM_MAX_OBS || !request->asof ||
      !request->step || !request->valid_until ||
      request->valid_until <= request->asof ||
      !tb_vol_norm_policy_valid(&request->policy)) return 0;

  for (size_t i = 0; i < request->n; i++) {
    const tb_bar *bar = &request->bars[i];
    if (!bar_ok(bar) || bar->t > request->asof) return 0;
    if (i && (bar->t <= request->bars[i - 1u].t ||
              bar->t - request->bars[i - 1u].t != request->step)) return 0;
  }
  const tb_bar *last = &request->bars[request->n - 1u];
  if (request->asof - last->t > request->max_staleness) return 0;

  out->valid_from = last->t;
  out->valid_until = request->valid_until;
  out->at = last->t;
  out->step = request->step;
  out->max_staleness = request->max_staleness;
  out->critical_z = request->policy.critical_z;
  out->regime = TB_VOL_REGIME_UNAVAILABLE;

  if (request->n < (size_t)request->policy.atr_period + 1u ||
      request->n - 1u < (size_t)request->policy.min_ewma_returns) {
    out->available = 0;
    out->reason = TB_VOL_NORM_REASON_INSUFFICIENT_WARMUP;
    return 1;
  }

  double tr_sum = 0.0;
  for (unsigned i = 1u; i <= request->policy.atr_period; i++) {
    tr_sum += true_range(request->bars[i - 1u].c, &request->bars[i]);
  }
  if (!isfinite(tr_sum)) {
    memset(out, 0, sizeof *out);
    return 0;
  }
  double atr = tr_sum / (double)request->policy.atr_period;
  for (size_t i = (size_t)request->policy.atr_period + 1u;
       i < request->n; i++) {
    double tr = true_range(request->bars[i - 1u].c, &request->bars[i]);
    atr = (atr * (double)(request->policy.atr_period - 1u) + tr) /
          (double)request->policy.atr_period;
  }

  double first_return = log(request->bars[1].c / request->bars[0].c);
  if (!isfinite(first_return)) {
    memset(out, 0, sizeof *out);
    return 0;
  }
  double variance = first_return * first_return;
  for (size_t i = 2u; i < request->n; i++) {
    double ret = log(request->bars[i].c / request->bars[i - 1u].c);
    if (!isfinite(ret)) {
      memset(out, 0, sizeof *out);
      return 0;
    }
    variance = request->policy.ewma_decay * variance +
               (1.0 - request->policy.ewma_decay) * (ret * ret);
  }
  if (!isfinite(atr) || !isfinite(variance) || atr < 0.0 ||
      variance < 0.0) {
    memset(out, 0, sizeof *out);
    return 0;
  }
  if (!(atr > 0.0) || !(variance > 0.0)) {
    out->available = 0;
    out->reason = TB_VOL_NORM_REASON_LOW_VOLATILITY;
    return 1;
  }

  double atr_se = 0.0, ewma_se = 0.0, effective = 0.0;
  if (!uncertainty_terms(request->policy.ewma_decay,
                         request->policy.atr_period,
                         &atr_se, &ewma_se, &effective) ||
      request->policy.critical_z * atr_se >= 1.0 ||
      request->policy.critical_z * ewma_se >= 1.0) {
    memset(out, 0, sizeof *out);
    return 0;
  }
  double relative = atr / last->c;
  double volatility = sqrt(variance);
  if (!isfinite(relative) || !(relative > 0.0) ||
      !isfinite(volatility) || !(volatility > 0.0)) {
    memset(out, 0, sizeof *out);
    return 0;
  }

  out->available = 1;
  out->reason = TB_VOL_NORM_REASON_NONE;
  out->atr = atr;
  out->atr_relative = relative;
  out->ewma_variance = variance;
  out->ewma_volatility = volatility;
  out->atr_relative_se = atr_se;
  out->ewma_relative_se = ewma_se;
  out->ewma_effective_returns = effective;
  if (relative < request->policy.regime_cut_low) {
    out->regime = TB_VOL_REGIME_LOW;
  } else if (relative < request->policy.regime_cut_high) {
    out->regime = TB_VOL_REGIME_NORMAL;
  } else {
    out->regime = TB_VOL_REGIME_HIGH;
  }
  return 1;
}

static int context_ok(const tb_volatility_context *context) {
  if (!context || !context->available ||
      context->reason != TB_VOL_NORM_REASON_NONE ||
      context->regime > TB_VOL_REGIME_HIGH || !context->at ||
      !context->step || !context->valid_from ||
      context->valid_from >= context->valid_until ||
      !isfinite(context->critical_z) ||
      !(context->critical_z > 0.0 && context->critical_z <= 3.0) ||
      !isfinite(context->atr) || !(context->atr > 0.0) ||
      !isfinite(context->atr_relative) ||
      !(context->atr_relative > 0.0) ||
      !isfinite(context->ewma_variance) ||
      !(context->ewma_variance > 0.0) ||
      !isfinite(context->ewma_volatility) ||
      !(context->ewma_volatility > 0.0) ||
      !isfinite(context->atr_relative_se) ||
      !(context->atr_relative_se >= 0.0) ||
      !isfinite(context->ewma_relative_se) ||
      !(context->ewma_relative_se >= 0.0)) return 0;
  return context->critical_z * context->atr_relative_se < 1.0 &&
         context->critical_z * context->ewma_relative_se < 1.0;
}

int tb_volatility_context_active(const tb_volatility_context *context,
                                 uint64_t asof) {
  if (!context_ok(context) || !asof || context->at != context->valid_from ||
      asof < context->valid_from || asof >= context->valid_until) return 0;
  return asof - context->valid_from <= context->max_staleness;
}

static int scaled_interval(double numerator, double denominator, double hw,
                           tb_normalized_value *out) {
  if (!out) return 0;
  memset(out, 0, sizeof *out);
  if (!isfinite(numerator) || !isfinite(denominator) ||
      !(denominator > 0.0) || !isfinite(hw) ||
      !(hw >= 0.0 && hw < 1.0)) return 0;
  double value = numerator / denominator;
  double low = numerator / (denominator * (1.0 + hw));
  double high = numerator / (denominator * (1.0 - hw));
  if (!isfinite(value) || !isfinite(low) || !isfinite(high)) return 0;
  if (low > high) {
    double swap = low;
    low = high;
    high = swap;
  }
  canonical_zero(&value);
  canonical_zero(&low);
  canonical_zero(&high);
  out->value = value;
  out->interval_low = low;
  out->interval_high = high;
  out->relative_half_width = hw;
  return 1;
}

int tb_vol_normalize_atr_distance(const tb_volatility_context *context,
                                  double close, double level,
                                  tb_normalized_value *out) {
  if (!out) return 0;
  memset(out, 0, sizeof *out);
  if (!context_ok(context) || !price_ok(close) || !price_ok(level)) return 0;
  double hw = context->critical_z * context->atr_relative_se;
  return scaled_interval(close - level, context->atr, hw, out);
}

int tb_vol_normalize_ewma_momentum(const tb_volatility_context *context,
                                   double past_close, uint64_t past_at,
                                   double current_close, unsigned elapsed_bars,
                                   tb_normalized_value *out) {
  if (!out) return 0;
  memset(out, 0, sizeof *out);
  if (!context_ok(context) || !price_ok(past_close) ||
      !price_ok(current_close) || !elapsed_bars || !past_at ||
      past_at >= context->at ||
      (uint64_t)elapsed_bars > UINT64_MAX / context->step ||
      context->at - past_at != (uint64_t)elapsed_bars * context->step) return 0;
  double ret = log(current_close / past_close);
  double scale = context->ewma_volatility * sqrt((double)elapsed_bars);
  if (!isfinite(ret) || !isfinite(scale) || !(scale > 0.0)) return 0;
  double hw = context->critical_z * context->ewma_relative_se;
  return scaled_interval(ret, scale, hw, out);
}

int tb_vol_normalize_trend(const tb_volatility_context *context,
                           double current_ma, double prior_ma,
                           tb_normalized_value *out) {
  if (!out) return 0;
  memset(out, 0, sizeof *out);
  if (!context_ok(context) || !price_ok(current_ma) ||
      !price_ok(prior_ma)) return 0;
  double hw = context->critical_z * context->atr_relative_se;
  return scaled_interval(current_ma - prior_ma, context->atr, hw, out);
}

int tb_structural_proximity_evaluate(const double *candidate,
                                     const double *reference,
                                     const double *weights, size_t n,
                                     double rms_radius, double axis_limit,
                                     tb_structural_proximity *out) {
  if (!out) return 0;
  memset(out, 0, sizeof *out);
  if (!candidate || !reference || !weights || n < 1u ||
      n > TB_VOL_NORM_MAX_FEATURES || !isfinite(rms_radius) ||
      !isfinite(axis_limit) || rms_radius < 0.0 || axis_limit < 0.0 ||
      rms_radius > 1e100 || axis_limit > 1e100) return 0;
  double sum_w = 0.0, sum_wd2 = 0.0, axis_max = 0.0;
  for (size_t i = 0; i < n; i++) {
    if (!isfinite(candidate[i]) || !isfinite(reference[i]) ||
        !isfinite(weights[i]) || !(weights[i] > 0.0) ||
        weights[i] > 1e100) return 0;
    double diff = fabs(candidate[i] - reference[i]);
    double term = weights[i] * diff * diff;
    sum_w += weights[i];
    sum_wd2 += term;
    if (!isfinite(diff) || !isfinite(sum_w) || !isfinite(sum_wd2) ||
        sum_wd2 < 0.0) return 0;
    if (diff > axis_max) axis_max = diff;
  }
  double rms = sqrt(sum_wd2 / sum_w);
  if (!isfinite(rms) || !(sum_w > 0.0)) return 0;
  out->rms = rms;
  out->axis_max = axis_max;
  out->within = rms <= rms_radius && axis_max <= axis_limit;
  return 1;
}

int tb_vol_normalized_pattern_validate(const tb_vol_normalized_pattern *pattern) {
  if (!pattern || pattern->regime > TB_VOL_REGIME_HIGH ||
      pattern->feature_count < 1u ||
      pattern->feature_count > TB_VOL_NORM_MAX_FEATURES ||
      !pattern->valid_from || pattern->valid_from >= pattern->valid_until) return 0;
  for (unsigned i = 0; i < TB_VOL_NORM_MAX_FEATURES; i++) {
    double value = pattern->feature[i];
    if (i < pattern->feature_count) {
      if (!isfinite(value) || fabs(value) > 1e100) return 0;
    } else if (!(value == 0.0)) {
      return 0;
    }
  }
  return 1;
}

int tb_vol_normalized_pattern_equivalent(const tb_vol_normalized_pattern *a,
                                         const tb_vol_normalized_pattern *b,
                                         double tolerance) {
  if (!isfinite(tolerance) || tolerance < 0.0 ||
      !tb_vol_normalized_pattern_validate(a) ||
      !tb_vol_normalized_pattern_validate(b) ||
      a->regime != b->regime ||
      a->feature_count != b->feature_count) return 0;
  for (unsigned i = 0; i < a->feature_count; i++) {
    if (fabs(a->feature[i] - b->feature[i]) > tolerance) return 0;
  }
  return 1;
}
