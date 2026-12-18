#include "trading_bot/shadow_service.h"

#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>

int main(void) {
  assert(tb_shadow_service_authority() == 1);
  assert(!strcmp(tb_shadow_service_mode(), "SHADOW_ONLY"));
  tb_shadow_service_record record;
  assert(tb_shadow_service_self_test(&record) == TB_SHADOW_ALLOWED);
  assert(record.schema == 1 && record.mode == TB_SHADOW_ONLY);
  assert(record.allowed == 1 && record.frozen == 0 && record.order_submitted == 0);
  assert(record.feature_abi == 1 && record.reason_code == A4N_ACCEPT);
  assert(record.hypothetical_outcome_recorded == 0 && record.decision_latency_us >= 0);
  assert(record.origin == 14400 && record.generation == 1);
  assert(record.deadline_ms == (14400ULL + 5ULL) * 60000ULL);
  assert(record.proposed_qty > 0 && record.entry > 0 && record.sl > 0 && record.tp > 0);
  assert(record.sl < record.entry && record.entry < record.tp);
  assert(record.spread_bps > 0 && record.fingerprint_valid == 1);
  unsigned nonzero = 0;
  for (unsigned i = 0; i < 32; i++) nonzero |= record.fingerprint[i];
  assert(nonzero != 0);

  tb_shadow_service_record rejected = {.schema = 99, .order_submitted = 99};
  assert(tb_shadow_service_evaluate(NULL, &rejected) == -1);
  assert(rejected.order_submitted == 0 && rejected.allowed == 0);
  tb_shadow_service_request bad = {.mode = 2};
  assert(tb_shadow_service_evaluate(&bad, &rejected) == -1);
  assert(rejected.mode == TB_SHADOW_ONLY && rejected.order_submitted == 0);
  unsigned char fp[32];
  assert(!tb_shadow_service_fingerprint(NULL, 20, (a4n_key){0}, fp));
  puts("M10 shadow service component PASS: SHADOW_ONLY pipeline, preview proposal and zero order-submission authority");
  return 0;
}
