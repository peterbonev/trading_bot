#ifndef TB_SHADOW_SERVICE_H
#define TB_SHADOW_SERVICE_H

#include "observed_shadow.h"
#include "trading_bot/status.h"

/* M10 read-only shadow boundary. The service link graph contains no broker or
 * order-submission implementation. A proposal is never submitted. */
#define TB_SHADOW_SERVICE_ABI 1u
#define TB_SHADOW_ONLY 1u

enum {
  TB_SHADOW_REJECTED = 0,
  TB_SHADOW_ALLOWED = 1,
  TB_SHADOW_FROZEN = 2
};

typedef struct {
  unsigned mode;              /* must equal TB_SHADOW_ONLY */
  const tb_observer *observer;
  unsigned min_contiguous;
  const a4j *journal;
  const a4g_model *model;
  a4n_key key;
  const a4g_node *evidence;   /* exact fingerprint is rechecked by a4g_route */
  tb_quote quote;
  uint64_t now_ms, max_quote_age_ms, evidence_ttl_min;
  const a4p_account *account;
  const a4p_policy *policy;
  const a4p_contract *contract;
} tb_shadow_service_request;

typedef struct {
  unsigned schema, mode, decision, allowed, frozen, order_submitted;
  unsigned feature_abi, reason_code, hypothetical_outcome_recorded;
  uint64_t origin, generation, quote_ms;
  a4n_key key;
  double bid, ask, spread_bps;
  double fee_bps, slip_bps, decision_latency_us;
  double proposed_qty, entry, sl, tp;
  uint64_t deadline_ms;       /* UTC epoch milliseconds */
  unsigned char fingerprint[32];
  unsigned fingerprint_valid;
} tb_shadow_service_record;

const char *tb_shadow_service_mode(void);
int tb_shadow_service_authority(void);
int tb_shadow_service_fingerprint(const tb_observer *observer,
                                  unsigned min_contiguous, a4n_key key,
                                  unsigned char out[32]);
/* Returns TB_SHADOW_ALLOWED/REJECTED/FROZEN for a valid read-only evaluation.
 * Returns -1 for invalid request or authority mode. It never submits orders. */
int tb_shadow_service_evaluate(const tb_shadow_service_request *request,
                               tb_shadow_service_record *out);
/* Deterministic signed-model-shaped fixture for component qualification only.
 * Data provenance is synthetic; no claim of authentic market observations. */
int tb_shadow_service_self_test(tb_shadow_service_record *out);

#endif
