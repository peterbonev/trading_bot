#include "trading_bot/shadow_service.h"

#include <stdio.h>
#include <string.h>

static void print_hex(const unsigned char bytes[32]) {
  for (unsigned i = 0; i < 32; i++) printf("%02x", bytes[i]);
}

static void print_record(const tb_shadow_service_record *record) {
  const char *decision = record->allowed ? "ALLOWED" :
                         record->frozen ? "FROZEN" : "REJECTED";
  printf("{\"schema\":\"TBM10SHADOW01\",\"mode\":\"SHADOW_ONLY\","
         "\"decision\":\"%s\",\"allowed\":%s,\"frozen\":%s,"
         "\"order_submitted\":false,\"broker_access\":false,"
         "\"shadow_only\":true,\"data_provenance\":\"synthetic_component\","
         "\"feature_abi\":%u,\"reason_code\":%u,"
         "\"hypothetical_outcome_recorded\":%s,"
         "\"origin\":%llu,\"generation\":%llu,\"quote_ms\":%llu,"
         "\"instrument\":%u,\"regime\":%u,\"side\":%u,\"horizon\":%u,\"action\":%u,"
         "\"bid\":%.17g,\"ask\":%.17g,\"spread_bps\":%.17g,"
         "\"fee_bps\":%.17g,\"slip_bps\":%.17g,\"decision_latency_us\":%.17g,"
         "\"proposed_qty\":%.17g,\"entry\":%.17g,\"sl\":%.17g,\"tp\":%.17g,"
         "\"fingerprint\":\"",
         decision, record->allowed ? "true" : "false",
         record->frozen ? "true" : "false",
         record->feature_abi, record->reason_code,
         record->hypothetical_outcome_recorded ? "true" : "false",
         (unsigned long long)record->origin,
         (unsigned long long)record->generation,
         (unsigned long long)record->quote_ms,
         record->key.instrument, record->key.regime, record->key.side,
         record->key.horizon, record->key.action,
         record->bid, record->ask, record->spread_bps,
         record->fee_bps, record->slip_bps, record->decision_latency_us,
         record->proposed_qty, record->entry, record->sl, record->tp);
  if (record->fingerprint_valid) print_hex(record->fingerprint);
  printf("\"}\n");
}

int main(int argc, char **argv) {
  if (argc == 2 && strcmp(argv[1], "--status") == 0) {
    printf("%s\norders_authorized=false\nbroker_access=false\n",
           tb_shadow_service_mode());
    return 0;
  }
  if (argc != 3 || strcmp(argv[1], "--shadow-only") != 0) {
    fprintf(stderr, "SHADOW_ONLY required: use --shadow-only --self-test\n");
    return 2;
  }
  if (strcmp(argv[2], "--self-test") == 0) {
    tb_shadow_service_record record;
    int rc = tb_shadow_service_self_test(&record);
    if (rc < 0) {
      fprintf(stderr, "SHADOW_SERVICE_COMPONENT_FAIL\n");
      return 3;
    }
    print_record(&record);
    return 0;
  }
  fprintf(stderr, "SHADOW_ONLY service accepts only the component self-test until an authenticated feed/model is provisioned\n");
  return 4;
}
