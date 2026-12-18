#define _POSIX_C_SOURCE 200809L
#include "trading_bot/causal_pivot.h"
#include "trading_bot/causal_statistics.h"
#include "trading_bot/cross_instrument.h"
#include "trading_bot/elliott_wave.h"
#include "trading_bot/shadow_journal.h"
#include "trading_bot/shadow_service.h"
#include "trading_bot/strategy_geometry.h"
#include "trading_bot/strategy_ontology.h"
#include "trading_bot/strategy_proposal.h"
#include "trading_bot/volatility_normalization.h"

#include <fcntl.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <time.h>
#include <unistd.h>

static uint64_t now_ns(void) {
  struct timespec ts;
  clock_gettime(CLOCK_MONOTONIC, &ts);
  return (uint64_t)ts.tv_sec * UINT64_C(1000000000) + (uint64_t)ts.tv_nsec;
}

static int compare_double(const void *a, const void *b) {
  double x = *(const double *)a, y = *(const double *)b;
  return (x > y) - (x < y);
}

typedef struct {
  const char *name;
  size_t samples;
  double p50_ms, p95_ms, p99_ms, max_ms, ops_per_second;
  double budget_p99_ms;
  int pass;
} metric;

static metric summarize(const char *name, const double *raw, size_t n,
                        double budget_p99_ms, double elapsed_seconds) {
  double *values = malloc(n * sizeof *values);
  if (!values) {
    metric failed = {name, n, 0, 0, 0, 0, 0, budget_p99_ms, 0};
    return failed;
  }
  memcpy(values, raw, n * sizeof *values);
  qsort(values, n, sizeof *values, compare_double);
  size_t i50 = (size_t)(.50 * (double)(n - 1));
  size_t i95 = (size_t)(.95 * (double)(n - 1));
  size_t i99 = (size_t)(.99 * (double)(n - 1));
  metric result = {
    .name = name, .samples = n,
    .p50_ms = values[i50] * 1000.0,
    .p95_ms = values[i95] * 1000.0,
    .p99_ms = values[i99] * 1000.0,
    .max_ms = values[n - 1] * 1000.0,
    .ops_per_second = elapsed_seconds > 0 ? (double)n / elapsed_seconds : 0,
    .budget_p99_ms = budget_p99_ms,
    .pass = values[i99] * 1000.0 <= budget_p99_ms
  };
  free(values);
  return result;
}

#define TIME_CALL(index, expression) do { \
  uint64_t start = now_ns(); \
  expression; \
  samples[index] = (double)(now_ns() - start) / 1e9; \
} while (0)

static void print_metric(const metric *m, int *first) {
  if (!*first) putchar(',');
  *first = 0;
  printf("{\"name\":\"%s\",\"samples\":%zu,\"p50_ms\":%.9g,"
         "\"p95_ms\":%.9g,\"p99_ms\":%.9g,\"max_ms\":%.9g,"
         "\"ops_per_second\":%.9g,\"budget_p99_ms\":%.9g,\"pass\":%s}",
         m->name, m->samples, m->p50_ms, m->p95_ms, m->p99_ms, m->max_ms,
         m->ops_per_second, m->budget_p99_ms, m->pass ? "true" : "false");
}

static void cpu_model(char out[160]) {
  memset(out, 0, 160);
  FILE *fp = fopen("/proc/cpuinfo", "r");
  char line[256];
  while (fp && fgets(line, sizeof line, fp)) {
    if (!strncmp(line, "model name", 10)) {
      char *colon = strchr(line, ':');
      if (colon) {
        colon++;
        while (*colon == ' ' || *colon == '\t') colon++;
        size_t n = strcspn(colon, "\r\n");
        if (n > 159) n = 159;
        memcpy(out, colon, n);
        out[n] = 0;
      }
      break;
    }
  }
  if (fp) fclose(fp);
  if (!out[0]) strcpy(out, "unknown");
}

static metric benchmark_harmonic(void) {
  const double p[5] = {200, 300, 238.2, 287.64, 221.4};
  tb_swing_point points[5];
  for (unsigned i = 0; i < 5; i++) points[i] = (tb_swing_point){p[i], 1000 + i * 10};
  const size_t n = 20000;
  double *samples = calloc(n, sizeof *samples);
  if (!samples) return (metric){.name = "harmonic_evaluate"};
  uint64_t start = now_ns();
  int ok = 1;
  for (size_t i = 0; i < n; i++) {
    tb_harmonic_match match;
    TIME_CALL(i, ok &= tb_harmonic_evaluate(points, .01, 2000, &match));
  }
  double elapsed = (double)(now_ns() - start) / 1e9;
  metric result = summarize("harmonic_evaluate", samples, n, 1.0, elapsed);
  free(samples);
  return ok ? result : (metric){.name = "harmonic_evaluate", .pass = 0};
}

static metric benchmark_elliott(void) {
  const double p[6] = {200, 210, 208, 224, 220.8, 232.8};
  tb_confirmed_pivot points[6];
  for (unsigned i = 0; i < 6; i++) {
    points[i] = (tb_confirmed_pivot){p[i], 1000 + i * 10u, 1005 + i * 10u,
                                     i & 1u ? 1 : -1};
  }
  const size_t n = 20000;
  double *samples = calloc(n, sizeof *samples);
  if (!samples) return (metric){.name = "elliott_evaluate"};
  uint64_t start = now_ns();
  int ok = 1;
  for (size_t i = 0; i < n; i++) {
    tb_elliott_match match;
    TIME_CALL(i, ok &= tb_elliott_evaluate(points, 1100, 1200, &match));
  }
  double elapsed = (double)(now_ns() - start) / 1e9;
  metric result = summarize("elliott_evaluate", samples, n, 1.0, elapsed);
  free(samples);
  return ok ? result : (metric){.name = "elliott_evaluate", .pass = 0};
}

static metric benchmark_pivot(void) {
  tb_pivot_state state;
  if (!tb_pivot_state_init(&state, 1)) return (metric){.name = "causal_pivot_push"};
  const size_t n = 100000;
  double *samples = calloc(n, sizeof *samples);
  if (!samples) return (metric){.name = "causal_pivot_push"};
  uint64_t start = now_ns();
  int ok = 1;
  for (size_t i = 0; i < n; i++) {
    double high = 103.0 + (double)(i & 1u) * .01;
    double low = 97.0 - (double)(i & 1u) * .01;
    tb_bar bar = {(uint64_t)i + 1u, 100.0, high, low, 100.0};
    tb_pivot_update update;
    TIME_CALL(i, ok &= tb_pivot_push(&state, bar, bar.t, &update));
  }
  double elapsed = (double)(now_ns() - start) / 1e9;
  metric result = summarize("causal_pivot_push", samples, n, .1, elapsed);
  free(samples);
  return ok ? result : (metric){.name = "causal_pivot_push", .pass = 0};
}

static void descriptor_base(tb_strategy *strategy, uint64_t instrument) {
  memset(strategy, 0, sizeof *strategy);
  strategy->broker_id = 1;
  strategy->instrument_id = instrument;
  strategy->family = TB_SF_FIBONACCI;
  strategy->variant_mask = TB_SO_FIB_RETRACEMENT;
  strategy->timeframe_minutes = 15;
  strategy->polarity = 1;
  strategy->parameter_count = 1;
  strategy->parameter[0] = .618;
  strategy->valid_from = 200;
  strategy->valid_until = 2000;
  strategy->evidence_id = 10 + instrument;
}

static metric benchmark_ontology(void) {
  tb_strategy input[7], output[7];
  for (unsigned i = 0; i < 7; i++) descriptor_base(&input[i], 20 + (i % 2));
  const size_t n = 20000;
  double *samples = calloc(n, sizeof *samples);
  if (!samples) return (metric){.name = "strategy_ontology_dedup"};
  uint64_t start = now_ns();
  int ok = 1;
  for (size_t i = 0; i < n; i++) {
    size_t required = 0;
    TIME_CALL(i, ok &= tb_so_deduplicate(input, 7, 500, .01, output, 7, &required));
  }
  double elapsed = (double)(now_ns() - start) / 1e9;
  metric result = summarize("strategy_ontology_dedup", samples, n, .1, elapsed);
  free(samples);
  return ok ? result : (metric){.name = "strategy_ontology_dedup", .pass = 0};
}

static metric benchmark_correlation(void) {
  uint64_t at[60];
  double x[60], y[60];
  x[0] = y[0] = 100;
  at[0] = 5;
  for (unsigned i = 0; i < 59; i++) {
    double common = .004 * sin((double)i * .73) + .002 * cos((double)i * .19);
    x[i + 1] = x[i] * exp(common);
    y[i + 1] = y[i] * exp(.8 * common + .001 * sin((double)i * 1.17));
    at[i + 1] = at[i] + 5;
  }
  const size_t n = 10000;
  double *samples = calloc(n, sizeof *samples);
  if (!samples) return (metric){.name = "correlation_evaluate"};
  uint64_t start = now_ns();
  int ok = 1;
  for (size_t i = 0; i < n; i++) {
    tb_correlation_result result;
    TIME_CALL(i, ok &= tb_correlation_evaluate(at, x, y, 60, at[59], 5,
                                                1.959963984540054, &result));
  }
  double elapsed = (double)(now_ns() - start) / 1e9;
  metric metric_result = summarize("correlation_evaluate", samples, n, 1.0, elapsed);
  free(samples);
  return ok ? metric_result : (metric){.name = "correlation_evaluate", .pass = 0};
}

static void pair_fixture(uint64_t at[120], double x[120], double y[120]) {
  uint64_t state = UINT64_C(123456789);
  double walk_x = 0, residual = 0;
  for (unsigned i = 0; i < 120; i++) {
    state = state * UINT64_C(6364136223846793005) + UINT64_C(1442695040888963407);
    walk_x += .004 * ((double)(state >> 11) / 9007199254740992.0 - .5);
    state = state * UINT64_C(6364136223846793005) + UINT64_C(1442695040888963407);
    residual = .55 * residual + .0015 * ((double)(state >> 11) / 9007199254740992.0 - .5);
    at[i] = (uint64_t)(i + 1u) * 15u;
    x[i] = exp(4.6 + walk_x);
    y[i] = exp(.3 + .8 * walk_x + residual);
  }
}

static metric benchmark_cointegration(void) {
  uint64_t at[120];
  double x[120], y[120];
  pair_fixture(at, x, y);
  const size_t n = 2000;
  double *samples = calloc(n, sizeof *samples);
  if (!samples) return (metric){.name = "cointegration_evaluate"};
  uint64_t start = now_ns();
  int ok = 1;
  for (size_t i = 0; i < n; i++) {
    tb_cointegration_result result;
    TIME_CALL(i, ok &= tb_cointegration_evaluate(at, x, y, 120, at[119], 15, 0, -3.0, &result));
  }
  double elapsed = (double)(now_ns() - start) / 1e9;
  metric result = summarize("cointegration_evaluate", samples, n, 10.0, elapsed);
  free(samples);
  return ok ? result : (metric){.name = "cointegration_evaluate", .pass = 0};
}

static metric benchmark_volatility_normalization(void) {
  tb_bar bars[120];
  for (unsigned i = 0; i < 120; i++) {
    double t = (double)i;
    double close = 100.0 + 0.03 * t + 0.25 * sin(t * 0.31) + 0.05 * cos(t * 0.17);
    double open = i ? bars[i - 1u].c : close;
    bars[i] = (tb_bar){(uint64_t)(i + 1u) * 5u, open,
                       fmax(open, close) + 0.08, fmin(open, close) - 0.08, close};
  }
  tb_vol_norm_request request = {
    .bars = bars,
    .n = 120,
    .asof = 600,
    .step = 5,
    .max_staleness = 5,
    .valid_until = 10000,
    .policy = {.atr_period = 14u, .min_ewma_returns = 20u,
               .ewma_decay = 0.94, .critical_z = 1.959963984540054,
               .regime_cut_low = 0.001, .regime_cut_high = 0.005}
  };
  const size_t n = 20000;
  double *samples = calloc(n, sizeof *samples);
  if (!samples) return (metric){.name = "volatility_normalization_pipeline"};
  uint64_t start = now_ns();
  int ok = 1;
  volatile double sink = 0;
  for (size_t i = 0; i < n; i++) {
    tb_volatility_context context;
    tb_normalized_value distance, momentum, trend;
    int step_ok = 0;
    TIME_CALL(i, step_ok = tb_volatility_context_evaluate(&request, &context) &&
                           context.available &&
                           tb_vol_normalize_atr_distance(&context, bars[119].c,
                                                         100.0, &distance) &&
                           tb_vol_normalize_ewma_momentum(&context, bars[115].c,
                                                          bars[115].t, bars[119].c,
                                                          4u, &momentum) &&
                           tb_vol_normalize_trend(&context, 100.2, 100.0, &trend));
    ok &= step_ok;
    if (step_ok) sink += distance.value + momentum.value + trend.value;
  }
  ok &= isfinite(sink) && sink != 0.0;
  double elapsed = (double)(now_ns() - start) / 1e9;
  metric result = summarize("volatility_normalization_pipeline", samples, n,
                            1.0, elapsed);
  free(samples);
  return ok ? result : (metric){.name = "volatility_normalization_pipeline", .pass = 0};
}

static void benchmark_bars_from_closes(const uint64_t *at, const double *close,
                                       tb_bar *bars, size_t n) {
  for (size_t i = 0; i < n; i++) {
    double open = i ? close[i - 1u] : close[i];
    bars[i] = (tb_bar){at[i], open, fmax(open, close[i]) * 1.001,
                       fmin(open, close[i]) * 0.999, close[i]};
  }
}

static metric benchmark_cross_instrument(void) {
  uint64_t at[120];
  double x[120], y[120];
  pair_fixture(at, x, y);
  tb_bar x_bars[120], y_bars[120];
  benchmark_bars_from_closes(at, x, x_bars, 120);
  benchmark_bars_from_closes(at, y, y_bars, 120);
  tb_vol_norm_policy np = {.atr_period = 14u, .min_ewma_returns = 20u,
                           .ewma_decay = 0.94,
                           .critical_z = 1.959963984540054,
                           .regime_cut_low = 0.001, .regime_cut_high = 0.005};
  tb_vol_norm_request xr = {.bars = x_bars, .n = 120, .asof = at[119],
                            .step = 15, .max_staleness = 15,
                            .valid_until = 4000, .policy = np};
  tb_vol_norm_request yr = xr;
  yr.bars = y_bars;
  tb_volatility_context xv, yv;
  if (!tb_volatility_context_evaluate(&xr, &xv) ||
      !tb_volatility_context_evaluate(&yr, &yv)) {
    return (metric){.name = "cross_instrument_pair", .pass = 0};
  }
  tb_cross_series a = {.broker_id = 1, .instrument_id = 10,
                       .timeframe_minutes = 15,
                       .price_kind = TB_CROSS_PRICE_MID,
                       .reference_price = 100.0, .at = at, .price = x,
                       .n = 120, .volatility = xv};
  tb_cross_series b = a;
  b.instrument_id = 11;
  b.price = y;
  b.volatility = yv;
  tb_cross_policy policy = {.asof = at[119], .max_staleness = 15,
                            .valid_until = 5000, .step = 15,
                            .lookback_bars = 10u, .cointegration_lags = 1u,
                            .critical_z = 1.959963984540054,
                            .critical_t = -3.0, .contradiction_limit = 0.5};
  const size_t n = 5000;
  double *samples = calloc(n, sizeof *samples);
  if (!samples) return (metric){.name = "cross_instrument_pair"};
  uint64_t start = now_ns();
  int ok = 1;
  volatile double sink = 0;
  for (size_t i = 0; i < n; i++) {
    tb_cross_result result;
    int step_ok = 0;
    TIME_CALL(i, step_ok = tb_cross_pair_evaluate(&a, &b, &policy, &result) &&
                           result.available && result.correlation.available &&
                           result.cointegration.available);
    ok &= step_ok;
    if (step_ok) sink += result.volatility_scaled_divergence;
  }
  ok &= isfinite(sink) && sink != 0.0;
  double elapsed = (double)(now_ns() - start) / 1e9;
  metric metric_result = summarize("cross_instrument_pair", samples, n,
                                   1.0, elapsed);
  free(samples);
  return ok ? metric_result : (metric){.name = "cross_instrument_pair", .pass = 0};
}

static metric benchmark_strategy_proposal(void) {
  const unsigned frames[6] = {5, 15, 30, 60, 240, 60};
  tb_strategy_candidate candidates[6];
  for (unsigned i = 0; i < 6; i++) {
    tb_vol_normalized_pattern pattern = {
      .regime = TB_VOL_REGIME_NORMAL,
      .feature_count = 3u,
      .feature = {0.5 + 0.01 * (double)i, -0.25, 1.25},
      .valid_from = 300,
      .valid_until = 10000
    };
    tb_strategy strategy;
    if (!tb_so_from_volatility(&pattern, 1, 10, frames[i], 1, 100u + i,
                               &strategy) ||
        !tb_sp_single_candidate(&strategy, 10.0 + (double)i, 2.0, 1.0,
                                0.85, 300, 0u, &candidates[i])) {
      return (metric){.name = "strategy_proposal_batch", .pass = 0};
    }
  }
  tb_strategy_policy policy = {
    .asof = 5000,
    .anchor_timeframe_minutes = 60u,
    .parameter_tolerance = 0.01,
    .critical_z = 1.96,
    .min_confidence = 0.6,
    .min_expected_net_bps = 2.0,
    .max_uncertainty_bps = 5.0,
    .require_anchor_alignment = 1u
  };
  const size_t n = 5000;
  double *samples = calloc(n, sizeof *samples);
  if (!samples) return (metric){.name = "strategy_proposal_batch"};
  uint64_t start = now_ns();
  int ok = 1;
  volatile double sink = 0;
  for (size_t i = 0; i < n; i++) {
    tb_strategy_evaluation evaluation;
    int step_ok = 0;
    TIME_CALL(i, step_ok = tb_sp_evaluate(candidates, 6, &policy,
                                          &evaluation) &&
                           evaluation.ranked_count == 6);
    ok &= step_ok;
    if (step_ok) sink += evaluation.candidate[0].lower_bound_bps;
  }
  ok &= isfinite(sink) && sink != 0.0;
  double elapsed = (double)(now_ns() - start) / 1e9;
  metric result = summarize("strategy_proposal_batch", samples, n, 1.0, elapsed);
  free(samples);
  return ok ? result : (metric){.name = "strategy_proposal_batch", .pass = 0};
}

static metric benchmark_observer(void) {
  static tb_observer observer;
  for (uint64_t t = 1; t <= 14400; t++) {
    double close = 100 + .001 * (double)t + .05 * sin((double)t * .17);
    tb_bar bar = {t, close - .01, close + .02, close - .02, close};
    if (!tb_observer_push(&observer, bar, t)) return (metric){.name = "observer_snapshot"};
  }
  const size_t n = 20000;
  double *samples = calloc(n, sizeof *samples);
  if (!samples) return (metric){.name = "observer_snapshot"};
  uint64_t start = now_ns();
  int ok = 1;
  for (size_t i = 0; i < n; i++) {
    a4b_snapshot snapshot;
    TIME_CALL(i, ok &= tb_observed_snapshot(&observer, 20, &snapshot));
  }
  double elapsed = (double)(now_ns() - start) / 1e9;
  metric result = summarize("observer_snapshot", samples, n, 1.0, elapsed);
  free(samples);
  return ok ? result : (metric){.name = "observer_snapshot", .pass = 0};
}

static metric benchmark_shadow_service(void) {
  const size_t n = 20;
  double *samples = calloc(n, sizeof *samples);
  if (!samples) return (metric){.name = "shadow_service_pipeline"};
  uint64_t start = now_ns();
  int ok = 1;
  for (size_t i = 0; i < n; i++) {
    tb_shadow_service_record record;
    TIME_CALL(i, ok &= tb_shadow_service_self_test(&record) == TB_SHADOW_ALLOWED);
  }
  double elapsed = (double)(now_ns() - start) / 1e9;
  metric result = summarize("shadow_service_pipeline", samples, n, 50.0, elapsed);
  free(samples);
  return ok ? result : (metric){.name = "shadow_service_pipeline", .pass = 0};
}

static tb_shadow_decision_meta shadow_bench_meta(uint64_t sequence) {
  tb_shadow_decision_meta meta;
  memset(&meta, 0, sizeof meta);
  meta.provider_id = 1;
  meta.feed_id = 2;
  meta.instrument_id = 3;
  meta.market_type_id = 4;
  meta.quote_sequence = sequence;
  for (unsigned i = 0; i < 32; i++) {
    meta.data_manifest_sha256[i] = (unsigned char)(1u + i);
    meta.model_sha256[i] = (unsigned char)(2u + i);
    meta.policy_sha256[i] = (unsigned char)(3u + i);
    meta.config_sha256[i] = (unsigned char)(4u + i);
    meta.session_scope_sha256[i] = (unsigned char)(5u + i);
  }
  return meta;
}

static tb_shadow_service_record shadow_bench_record(uint64_t origin) {
  tb_shadow_service_record record;
  memset(&record, 0, sizeof record);
  record.schema = 1;
  record.mode = TB_SHADOW_ONLY;
  record.decision = TB_SHADOW_REJECTED;
  record.reason_code = A4N_REJECT;
  record.feature_abi = 1;
  record.origin = origin;
  record.generation = 1;
  record.quote_ms = origin * 60000ULL;
  record.key = (a4n_key){.instrument = 0, .regime = 2, .side = 0,
                         .horizon = 5, .action = 1};
  record.bid = 99.99;
  record.ask = 100.01;
  record.spread_bps = 2.0;
  return record;
}

static metric benchmark_shadow_journal_append(void) {
  char directory[] = "/tmp/tbm10append-XXXXXX";
  if (!mkdtemp(directory))
    return (metric){.name = "shadow_journal_append"};
  char path[512];
  int written = snprintf(path, sizeof path, "%s/journal.bin", directory);
  if (written <= 0 || (size_t)written >= sizeof path) {
    rmdir(directory);
    return (metric){.name = "shadow_journal_append"};
  }
  tb_shadow_journal journal;
  if (!tb_shadow_journal_open(path, &journal)) {
    rmdir(directory);
    return (metric){.name = "shadow_journal_append"};
  }
  const size_t n = 64;
  double *samples = calloc(n, sizeof *samples);
  if (!samples) {
    (void)tb_shadow_journal_close(&journal);
    unlink(path);
    rmdir(directory);
    return (metric){.name = "shadow_journal_append"};
  }
  uint64_t start = now_ns();
  int ok = 1;
  for (size_t i = 0; i < n; i++) {
    uint64_t origin = 14400u + (uint64_t)i;
    tb_shadow_decision_meta meta = shadow_bench_meta((uint64_t)i + 1u);
    tb_shadow_service_record record = shadow_bench_record(origin);
    TIME_CALL(i, ok &= tb_shadow_journal_append_decision(
                       &journal, &meta, &record, NULL) == TB_SHADOW_JOURNAL_OK);
  }
  double elapsed = (double)(now_ns() - start) / 1e9;
  int close_ok = tb_shadow_journal_close(&journal);
  unlink(path);
  rmdir(directory);
  metric result = summarize("shadow_journal_append", samples, n, 50.0, elapsed);
  free(samples);
  return ok && close_ok ? result
                        : (metric){.name = "shadow_journal_append", .pass = 0};
}

static metric benchmark_shadow_journal_verify(void) {
  char directory[] = "/tmp/tbm10verify-XXXXXX";
  if (!mkdtemp(directory))
    return (metric){.name = "shadow_journal_verify"};
  char path[512];
  int written = snprintf(path, sizeof path, "%s/journal.bin", directory);
  if (written <= 0 || (size_t)written >= sizeof path) {
    rmdir(directory);
    return (metric){.name = "shadow_journal_verify"};
  }
  tb_shadow_journal journal;
  if (!tb_shadow_journal_open(path, &journal)) {
    rmdir(directory);
    return (metric){.name = "shadow_journal_verify"};
  }
  int prepare_ok = 1;
  for (size_t i = 0; i < 32; i++) {
    tb_shadow_decision_meta meta = shadow_bench_meta((uint64_t)i + 1u);
    tb_shadow_service_record record = shadow_bench_record(14400u + (uint64_t)i);
    prepare_ok &= tb_shadow_journal_append_decision(
                    &journal, &meta, &record, NULL) == TB_SHADOW_JOURNAL_OK;
  }
  prepare_ok &= tb_shadow_journal_close(&journal);
  if (!prepare_ok) {
    unlink(path);
    rmdir(directory);
    return (metric){.name = "shadow_journal_verify"};
  }
  const size_t n = 16;
  double *samples = calloc(n, sizeof *samples);
  if (!samples) {
    unlink(path);
    rmdir(directory);
    return (metric){.name = "shadow_journal_verify"};
  }
  uint64_t start = now_ns();
  int ok = 1;
  for (size_t i = 0; i < n; i++) {
    tb_shadow_journal_summary summary;
    TIME_CALL(i, ok &= tb_shadow_journal_verify(path, &summary) &&
                    summary.decisions == 32 && !summary.order_submitted_any);
  }
  double elapsed = (double)(now_ns() - start) / 1e9;
  unlink(path);
  rmdir(directory);
  metric result = summarize("shadow_journal_verify", samples, n, 50.0, elapsed);
  free(samples);
  return ok ? result
            : (metric){.name = "shadow_journal_verify", .pass = 0};
}

static metric benchmark_journal(size_t pairs) {
  char directory[] = "/tmp/tbm09j-XXXXXX";
  if (!mkdtemp(directory)) return (metric){.name = "durable_journal_pair"};
  int dirfd = open(directory, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
  a4j journal;
  if (dirfd < 0 || !a4j_open(&journal, dirfd, 1)) {
    if (dirfd >= 0) close(dirfd);
    return (metric){.name = "durable_journal_pair"};
  }
  double *samples = calloc(pairs, sizeof *samples);
  if (!samples) {
    a4j_close(&journal);
    unlinkat(dirfd, "a4_settlement.jrn", 0);
    close(dirfd);
    rmdir(directory);
    return (metric){.name = "durable_journal_pair"};
  }
  unsigned char fingerprint[32];
  for (unsigned i = 0; i < 32; i++) fingerprint[i] = (unsigned char)(i + 1u);
  uint64_t start = now_ns();
  int ok = 1;
  for (size_t i = 0; i < pairs; i++) {
    uint64_t id = (uint64_t)i + 1u;
    TIME_CALL(i, ok &= a4j_propose(&journal, id, id * 2u, fingerprint) &&
                    a4j_settle(&journal, id, id, id * 2u + 1u, .001));
  }
  double elapsed = (double)(now_ns() - start) / 1e9;
  a4j_close(&journal);
  unlinkat(dirfd, "a4_settlement.jrn", 0);
  close(dirfd);
  rmdir(directory);
  metric result = summarize("durable_journal_pair", samples, pairs, 50.0, elapsed);
  free(samples);
  return ok ? result : (metric){.name = "durable_journal_pair", .pass = 0};
}

int main(int argc, char **argv) {
  size_t journal_pairs = 64;
  if (argc == 3 && !strcmp(argv[1], "--journal-pairs")) {
    char *end = NULL;
    unsigned long value = strtoul(argv[2], &end, 10);
    if (!end || *end || value < 1 || value > 128) {
      fprintf(stderr, "invalid --journal-pairs\n");
      return 2;
    }
    journal_pairs = (size_t)value;
  } else if (argc != 1) {
    fprintf(stderr, "usage: m09_benchmark [--journal-pairs N]\n");
    return 2;
  }

  metric metrics[13];
  metrics[0] = benchmark_harmonic();
  metrics[1] = benchmark_elliott();
  metrics[2] = benchmark_pivot();
  metrics[3] = benchmark_ontology();
  metrics[4] = benchmark_correlation();
  metrics[5] = benchmark_cointegration();
  metrics[6] = benchmark_observer();
  metrics[7] = benchmark_journal(journal_pairs);
  metrics[8] = benchmark_volatility_normalization();
  metrics[9] = benchmark_cross_instrument();
  metrics[10] = benchmark_strategy_proposal();
  metrics[11] = benchmark_shadow_journal_append();
  metrics[12] = benchmark_shadow_journal_verify();
  metric shadow = benchmark_shadow_service();

  int all_pass = 1;
  for (unsigned i = 0; i < 13; i++) all_pass &= metrics[i].pass;
  all_pass &= shadow.pass;
  struct rusage usage;
  getrusage(RUSAGE_SELF, &usage);
  char cpu[160];
  cpu_model(cpu);
  int cpu_target = strstr(cpu, "Ryzen 7 5700U") != NULL;
  for (size_t i = 0; cpu[i]; i++) if (cpu[i] == '"' || cpu[i] == '\\') cpu[i] = ' ';

  printf("{\"schema\":\"TBM09BENCH01\",\"status\":\"%s\","
         "\"physical_hardware_qualified\":false,\"target_cpu_match\":%s,"
         "\"cpu_model\":\"%s\",\"max_rss_kib\":%ld,"
         "\"physical_storage_verified\":false,"
         "\"policy_note\":\"component budgets are research defaults; operator must approve release budgets on Ryzen 7 5700U and physical SSD\","
         "\"metrics\":[",
         all_pass ? "COMPONENT_PASS" : "COMPONENT_FAIL",
         cpu_target ? "true" : "false", cpu, usage.ru_maxrss);
  int first = 1;
  for (unsigned i = 0; i < 13; i++) print_metric(&metrics[i], &first);
  print_metric(&shadow, &first);
  printf("]}\n");
  return all_pass ? 0 : 1;
}
