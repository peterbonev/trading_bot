#include "trading_bot/shadow_journal.h"
#include "trading_bot/shadow_replay.h"
#include "trading_bot/shadow_service.h"

#include <openssl/sha.h>
#include <stdio.h>
#include <string.h>

static void print_hex(const unsigned char bytes[32]) {
  for (unsigned i = 0; i < 32; i++) printf("%02x", bytes[i]);
}

static void hex32(const unsigned char bytes[32], char out[65]) {
  static const char digits[] = "0123456789abcdef";
  for (unsigned i = 0; i < 32; i++) {
    out[2u * i] = digits[bytes[i] >> 4];
    out[2u * i + 1u] = digits[bytes[i] & 15u];
  }
  out[64] = '\0';
}

static int label_hash(const char *label, unsigned char out[32]) {
  return SHA256((const unsigned char *)label, strlen(label), out) != NULL;
}

static int synthetic_meta(const tb_shadow_service_record *record,
                          tb_shadow_decision_meta *meta) {
  if (!record || !meta) return 0;
  memset(meta, 0, sizeof *meta);
  meta->quote_sequence = record->origin ? record->origin : 1u;
  return label_hash("TBSHADOW-SYNTHETIC-DATA-V1", meta->data_manifest_sha256) &&
         label_hash("TBSHADOW-COMPONENT-FIXTURE-MODEL-V1", meta->model_sha256) &&
         label_hash("TBSHADOW-COMPONENT-POLICY-V1", meta->policy_sha256) &&
         label_hash("TBSHADOW-COMPONENT-CONFIG-V1", meta->config_sha256) &&
         label_hash("TBSHADOW-COMPONENT-SESSION-V1", meta->session_scope_sha256);
}

static void print_record(const tb_shadow_service_record *record,
                         const tb_shadow_decision_entry *entry,
                         int appended, int duplicate, uint64_t journal_records) {
  const char *decision = record->allowed ? "ALLOWED" :
                         record->frozen ? "FROZEN" : "REJECTED";
  char head[65];
  printf("{\"schema\":\"TBM10SHADOW01\",\"mode\":\"SHADOW_ONLY\","
         "\"decision\":\"%s\",\"allowed\":%s,\"frozen\":%s,"
         "\"order_submitted\":false,\"broker_access\":false,"
         "\"shadow_only\":true,\"data_provenance\":\"synthetic_component\","
         "\"feature_abi\":%u,\"reason_code\":%u,"
         "\"hypothetical_outcome_recorded\":%s,"
         "\"origin\":%llu,\"generation\":%llu,\"quote_ms\":%llu,"
         "\"deadline_ms\":%llu,"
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
         (unsigned long long)record->deadline_ms,
         record->key.instrument, record->key.regime, record->key.side,
         record->key.horizon, record->key.action,
         record->bid, record->ask, record->spread_bps,
         record->fee_bps, record->slip_bps, record->decision_latency_us,
         record->proposed_qty, record->entry, record->sl, record->tp);
  if (record->fingerprint_valid) print_hex(record->fingerprint);
  printf("\"");
  if (entry) {
    hex32(entry->record_hash, head);
    printf(",\"journal_sequence\":%llu,\"journal_records\":%llu,"
           "\"journal_appended\":%s,\"journal_duplicate\":%s,"
           "\"journal_head\":\"%s\",\"model_qualified\":%s,"
           "\"authentic_market_data\":%s",
           (unsigned long long)entry->sequence,
           (unsigned long long)journal_records,
           appended ? "true" : "false",
           duplicate ? "true" : "false", head,
           entry->meta.model_qualified ? "true" : "false",
           entry->meta.authentic_market_data ? "true" : "false");
  }
  printf("}\n");
}

static void print_journal_summary(const char *status,
                                  const tb_shadow_journal_summary *summary) {
  char head[65];
  hex32(summary->head_hash, head);
  printf("{\"schema\":\"TBM10SHADOWJOURNAL01\",\"mode\":\"SHADOW_ONLY\","
         "\"status\":\"%s\",\"shadow_only\":true,\"broker_access\":false,"
         "\"order_submitted_any\":false,\"data_provenance\":\"journal_verification_only\","
         "\"records\":%llu,\"decisions\":%llu,\"allowed\":%llu,"
         "\"rejected\":%llu,\"frozen\":%llu,\"outcomes\":%llu,"
         "\"last_sequence\":%llu,\"head_hash\":\"%s\","
         "\"model_qualified_any\":%s,\"authentic_market_data_any\":%s}\n",
         status,
         (unsigned long long)summary->records,
         (unsigned long long)summary->decisions,
         (unsigned long long)summary->allowed,
         (unsigned long long)summary->rejected,
         (unsigned long long)summary->frozen,
         (unsigned long long)summary->outcomes,
         (unsigned long long)summary->last_sequence, head,
         summary->model_qualified_any ? "true" : "false",
         summary->authentic_market_data_any ? "true" : "false");
}

static void print_replay_summary(const tb_shadow_replay_summary *s) {
  char journal_head[65], plan_hash[65], stream_hash[65], model_hash[65];
  char policy_hash[65], config_hash[65], session_hash[65];
  hex32(s->journal_head, journal_head);
  hex32(s->plan_sha256, plan_hash);
  hex32(s->stream_sha256, stream_hash);
  hex32(s->model_sha256, model_hash);
  hex32(s->policy_sha256, policy_hash);
  hex32(s->config_sha256, config_hash);
  hex32(s->session_scope_sha256, session_hash);
  const char *status = s->status == TB_SHADOW_REPLAY_OK ? "COMPLETE" :
                       s->status == TB_SHADOW_REPLAY_INCOMPLETE ? "INCOMPLETE" :
                       "INVALID";
  printf("{\"schema\":\"TBM10SHADOWREPLAY01\",\"mode\":\"SHADOW_ONLY\","
         "\"status\":\"%s\",\"shadow_only\":true,\"broker_access\":false,"
         "\"order_submitted_any\":false,"
         "\"data_provenance\":\"canonical_tbqseq01_component_fixture\","
         "\"model_mode\":\"component_fixture_v1\",\"model_qualified\":false,"
         "\"authentic_market_data\":false,\"campaign_qualified\":false,"
         "\"bars\":%llu,\"eligible_origins\":%llu,\"warmup_skips\":%llu,"
         "\"decisions\":%llu,\"allowed\":%llu,\"rejected\":%llu,\"frozen\":%llu,"
         "\"outcomes\":%llu,\"pending_outcomes\":%llu,"
         "\"first_origin\":%llu,\"last_origin\":%llu,\"completed_origin\":%llu,"
         "\"journal_sequence\":%llu,\"journal_head\":\"%s\","
         "\"plan_sha256\":\"%s\",\"stream_sha256\":\"%s\","
         "\"model_sha256\":\"%s\",\"policy_sha256\":\"%s\","
         "\"config_sha256\":\"%s\",\"session_scope_sha256\":\"%s\","
         "\"provider_id\":%u,\"feed_id\":%u,\"instrument_id\":%u,"
         "\"market_type_id\":%u,\"key_instrument\":%u,\"key_regime\":%u,"
         "\"key_side\":%u,\"key_horizon\":%u,\"key_action\":%u}\n",
         status,
         (unsigned long long)s->bars,
         (unsigned long long)s->eligible_origins,
         (unsigned long long)s->warmup_skips,
         (unsigned long long)s->decisions,
         (unsigned long long)s->allowed,
         (unsigned long long)s->rejected,
         (unsigned long long)s->frozen,
         (unsigned long long)s->outcomes,
         (unsigned long long)s->pending_outcomes,
         (unsigned long long)s->first_origin,
         (unsigned long long)s->last_origin,
         (unsigned long long)s->completed_origin,
         (unsigned long long)s->journal_sequence, journal_head,
         plan_hash, stream_hash, model_hash, policy_hash, config_hash,
         session_hash, s->provider_id, s->feed_id, s->instrument_id,
         s->market_type_id, s->key.instrument, s->key.regime,
         s->key.side, s->key.horizon, s->key.action);
}

int main(int argc, char **argv) {
  if (argc == 2 && strcmp(argv[1], "--status") == 0) {
    printf("%s\norders_authorized=false\nbroker_access=false\n",
           tb_shadow_service_mode());
    return 0;
  }
  if (argc < 2 || strcmp(argv[1], "--shadow-only") != 0) {
    fprintf(stderr, "SHADOW_ONLY required: use --shadow-only --self-test [--journal PATH] "
                    "or --shadow-only --verify-journal PATH\n");
    return 2;
  }
  if (argc == 3 && strcmp(argv[2], "--self-test") == 0) {
    tb_shadow_service_record record;
    int rc = tb_shadow_service_self_test(&record);
    if (rc < 0) {
      fprintf(stderr, "SHADOW_SERVICE_COMPONENT_FAIL\n");
      return 3;
    }
    print_record(&record, NULL, 0, 0, 0);
    return 0;
  }
  if (argc == 5 && strcmp(argv[2], "--self-test") == 0 &&
      strcmp(argv[3], "--journal") == 0) {
    tb_shadow_service_record record;
    int rc = tb_shadow_service_self_test(&record);
    if (rc < 0 || record.order_submitted != 0 || record.mode != TB_SHADOW_ONLY) {
      fprintf(stderr, "SHADOW_SERVICE_COMPONENT_FAIL\n");
      return 3;
    }
    tb_shadow_decision_meta meta;
    if (!synthetic_meta(&record, &meta)) {
      fprintf(stderr, "shadow journal provenance failed\n");
      return 5;
    }
    tb_shadow_journal journal;
    if (!tb_shadow_journal_open(argv[4], &journal)) {
      fprintf(stderr, "shadow journal open failed\n");
      return 5;
    }
    tb_shadow_decision_entry entry;
    int append_rc = tb_shadow_journal_append_decision(&journal, &meta, &record, &entry);
    if (append_rc == TB_SHADOW_JOURNAL_ERROR) {
      (void)tb_shadow_journal_close(&journal);
      fprintf(stderr, "shadow journal append failed\n");
      return 5;
    }
    uint64_t records = journal.sequence;
    if (!tb_shadow_journal_close(&journal)) {
      fprintf(stderr, "shadow journal close failed\n");
      return 5;
    }
    const tb_shadow_service_record *shown =
      append_rc == TB_SHADOW_JOURNAL_DUPLICATE ? &entry.record : &record;
    print_record(shown, &entry, append_rc == TB_SHADOW_JOURNAL_OK,
                 append_rc == TB_SHADOW_JOURNAL_DUPLICATE, records);
    return 0;
  }
  if (argc == 4 && strcmp(argv[2], "--verify-journal") == 0) {
    tb_shadow_journal_summary summary;
    int ok = tb_shadow_journal_verify(argv[3], &summary);
    print_journal_summary(ok ? "VALID" : "INVALID", &summary);
    if (!ok) {
      fprintf(stderr, "shadow journal verification failed\n");
      return 1;
    }
    return 0;
  }
  if (argc == 6 && strcmp(argv[2], "--replay-plan") == 0) {
    tb_shadow_replay_plan plan;
    tb_shadow_replay_summary summary;
    memset(&summary, 0, sizeof summary);
    summary.status = TB_SHADOW_REPLAY_INVALID;
    if (!tb_shadow_replay_load_plan(argv[3], &plan)) {
      print_replay_summary(&summary);
      fprintf(stderr, "shadow replay plan invalid\n");
      return 6;
    }
    int rc = tb_shadow_replay_tbq(&plan, argv[4], argv[5], &summary);
    print_replay_summary(&summary);
    if (rc == TB_SHADOW_REPLAY_OK) return 0;
    if (rc == TB_SHADOW_REPLAY_INCOMPLETE) return 1;
    fprintf(stderr, "shadow replay failed\n");
    return 6;
  }
  fprintf(stderr, "SHADOW_ONLY service accepts only --self-test, --verify-journal or --replay-plan; "
                  "no authenticated feed or qualified model is provisioned\n");
  return 4;
}
