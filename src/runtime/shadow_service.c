#include "trading_bot/shadow_service.h"

#include <math.h>
#include <string.h>
#include <time.h>

_Static_assert(TB_SHADOW_SERVICE_ABI == 1u && TB_SHADOW_ONLY == 1u,
               "shadow service ABI");

const char *tb_shadow_service_mode(void) {
  return "SHADOW_ONLY";
}

static uint64_t monotonic_ns(void) {
  struct timespec ts;
  clock_gettime(CLOCK_MONOTONIC, &ts);
  return (uint64_t)ts.tv_sec * UINT64_C(1000000000) + (uint64_t)ts.tv_nsec;
}

int tb_shadow_service_authority(void) {
  return 1; /* structural read-only service; no order-submission symbol exists */
}

typedef struct {
  const a4g_node *node;
} lookup_context;

static int lookup_node(void *opaque, const unsigned char fp[32], a4g_node *out) {
  const lookup_context *ctx = opaque;
  if (!ctx || !ctx->node || !out || !fp) return 0;
  *out = *ctx->node;
  return 1;
}

int tb_shadow_service_fingerprint(const tb_observer *observer,
                                  unsigned min_contiguous, a4n_key key,
                                  unsigned char out[32]) {
  if (!observer || !out || !min_contiguous || !a4n_key_ok(key)) return 0;
  tb_bar bars[61];
  a4t_bar tensor_bars[61];
  a4b_snapshot snapshot;
  a4t_tensor tensor;
  double raw[A4G_FEATURES];
  if (!tb_observer_bars(observer, 60, bars, 61) ||
      !tb_observed_snapshot(observer, min_contiguous, &snapshot)) return 0;
  for (unsigned i = 0; i < 61; i++) {
    tensor_bars[i] = (a4t_bar){bars[i].t, bars[i].o, bars[i].h, bars[i].l, bars[i].c};
  }
  if (!a4t_build(tensor_bars, &tensor) || !a4g_flat(&tensor, raw) ||
      !a4g_fingerprint(key, raw, out)) {
    memset(out, 0, 32);
    return 0;
  }
  return 1;
}

int tb_shadow_service_evaluate(const tb_shadow_service_request *request,
                               tb_shadow_service_record *out) {
  uint64_t started = monotonic_ns();
  if (!out) return -1;
  memset(out, 0, sizeof *out);
  out->schema = 1;
  out->feature_abi = 1;
  out->mode = TB_SHADOW_ONLY;
  if (!request || request->mode != TB_SHADOW_ONLY || !request->observer ||
      !request->journal || !request->model || !request->account ||
      !request->policy || !request->contract || !request->evidence) {
    out->decision = TB_SHADOW_REJECTED;
    return -1;
  }
  out->origin = request->now_ms / 60000u;
  out->generation = request->model->generation;
  out->quote_ms = request->quote.timestamp_ms;
  out->key = request->key;
  out->bid = request->quote.bid;
  out->ask = request->quote.ask;
  out->fee_bps = request->contract->fee_bps;
  out->slip_bps = request->contract->slip_bps;
  if (isfinite(out->bid) && isfinite(out->ask) && out->bid > 0 && out->ask >= out->bid) {
    out->spread_bps = 10000.0 * (log(out->ask) - log(out->bid));
  }
  unsigned char computed[32];
  if (tb_shadow_service_fingerprint(request->observer, request->min_contiguous,
                                    request->key, computed)) {
    memcpy(out->fingerprint, computed, 32);
    out->fingerprint_valid = 1;
  }

  lookup_context lookup = {.node = request->evidence};
  tb_shadow_request native = {
    .journal = request->journal, .model = request->model, .key = request->key,
    .quote = request->quote, .now_ms = request->now_ms,
    .max_quote_age_ms = request->max_quote_age_ms,
    .evidence_ttl_min = request->evidence_ttl_min,
    .account = request->account, .policy = request->policy,
    .contract = request->contract, .lookup = lookup_node, .lookup_ctx = &lookup
  };
  tb_shadow_result result;
  int rc = tb_shadow_evaluate_observed(request->observer,
                                       request->min_contiguous, &native, &result);
  out->reason_code = (unsigned)rc;
  if (rc == A4N_ACCEPT) {
    out->decision = TB_SHADOW_ALLOWED;
    out->allowed = 1;
    out->proposed_qty = result.order.qty;
    out->entry = result.order.entry;
    out->sl = result.order.stop;
    out->tp = result.order.target;
    if (result.order.deadline > UINT64_MAX / 60000ULL) {
      *out = (tb_shadow_service_record){0};
      return -1;
    }
    out->deadline_ms = result.order.deadline * 60000ULL;
    memcpy(out->fingerprint, result.fingerprint, 32);
    out->fingerprint_valid = 1;
  } else if (rc == A4N_FLATTEN) {
    out->decision = TB_SHADOW_FROZEN;
    out->frozen = 1;
  } else {
    out->decision = TB_SHADOW_REJECTED;
  }
  out->order_submitted = 0;
  out->hypothetical_outcome_recorded = 0;
  out->decision_latency_us = (double)(monotonic_ns() - started) / 1000.0;
  return (int)out->decision;
}

static int fixture_observer(tb_observer *observer) {
  memset(observer, 0, sizeof *observer);
  for (uint64_t t = 1; t <= 14400; t++) {
    tb_bar bar = {t, 100.0, 100.1, 99.9, 100.0};
    if (!tb_observer_push(observer, bar, t)) return 0;
  }
  for (unsigned f = 0; f < TB_FRAMES; f++) {
    tb_indicators *x = &observer->indicators.frame[f].last;
    x->regime = x->di = 1;
    x->macd = x->roc = x->momentum[0] = 1.0;
    x->rsi = 60.0;
    x->adx = 25.0;
    x->atr = 1.0;
    x->lower = 96.0;
    x->upper = 104.0;
    x->pivot_valid = 1;
    const double pivots[7] = {99, 98, 99, 102, 97, 96, 95};
    memcpy(x->pivot, pivots, sizeof pivots);
  }
  return 1;
}

int tb_shadow_service_self_test(tb_shadow_service_record *out) {
  if (!out) return -1;
  memset(out, 0, sizeof *out);
  static tb_observer observer;
  if (!fixture_observer(&observer)) return -1;
  a4g_model model;
  memset(&model, 0, sizeof model);
  a4n_key key = {.instrument = 0, .regime = 2, .side = 0, .horizon = 5, .action = 1};
  model.id = a4n_id(key);
  model.generation = 1;
  model.fit_end = 60;
  model.qualified_end = 120;
  for (unsigned i = 0; i < A4G_FEATURES; i++) model.scale[i] = 1.0;
  model.w[A4N_PARAMS - 1] = .05;
  model.ready = 1;
  a4p_account account = {
    .equity = 10000, .free_margin = 10000, .reconciled = 1,
    .asof = 14400, .session_end = 14460
  };
  a4p_policy policy = {
    .total_margin_fraction = .35, .total_risk_fraction = .02,
    .trade_risk_fraction = .01, .score_asof = 14399
  };
  a4p_contract contract = {1, 20, 1, 1, 0, 0};
  tb_quote quote = {14400ULL * 60000ULL, 99.99, 100.01};
  a4g_node evidence;
  memset(&evidence, 0, sizeof evidence);
  evidence.e.key = key;
  evidence.e.asof = 14399;
  evidence.e.count = 30;
  evidence.e.verified = 1;
  evidence.e.min_p = .5;
  evidence.e.min_net = .01;
  a4j journal;
  memset(&journal, 0, sizeof journal);
  journal.fd = 0; /* in-memory read-only admission fixture, never appended */
  journal.blocked = 0;
  if (!tb_shadow_service_fingerprint(&observer, 20, key, evidence.fp)) return -1;
  tb_shadow_service_request request = {
    .mode = TB_SHADOW_ONLY, .observer = &observer, .min_contiguous = 20,
    .journal = &journal, .model = &model, .key = key, .evidence = &evidence,
    .quote = quote, .now_ms = quote.timestamp_ms, .max_quote_age_ms = 1000,
    .evidence_ttl_min = 20, .account = &account, .policy = &policy,
    .contract = &contract
  };
  return tb_shadow_service_evaluate(&request, out);
}
