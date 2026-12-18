#include "trading_bot/shadow_journal.h"

#include <assert.h>
#include <fcntl.h>
#include <math.h>
#include <openssl/sha.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

static void hash_text(const char *text, unsigned char out[32]) {
  assert(SHA256((const unsigned char *)text, strlen(text), out) != NULL);
}

static tb_shadow_decision_meta make_meta(const char *tag, uint64_t sequence) {
  tb_shadow_decision_meta meta;
  memset(&meta, 0, sizeof meta);
  char label[128];
  snprintf(label, sizeof label, "data:%s", tag);
  hash_text(label, meta.data_manifest_sha256);
  snprintf(label, sizeof label, "model:%s", tag);
  hash_text(label, meta.model_sha256);
  snprintf(label, sizeof label, "policy:%s", tag);
  hash_text(label, meta.policy_sha256);
  snprintf(label, sizeof label, "config:%s", tag);
  hash_text(label, meta.config_sha256);
  snprintf(label, sizeof label, "session:%s", tag);
  hash_text(label, meta.session_scope_sha256);
  meta.provider_id = 1;
  meta.feed_id = 2;
  meta.instrument_id = 3;
  meta.market_type_id = 4;
  meta.quote_sequence = sequence;
  return meta;
}

static void fill_fingerprint(unsigned char fp[32], unsigned seed) {
  for (unsigned i = 0; i < 32; i++) fp[i] = (unsigned char)(seed + i + 1);
}

static tb_shadow_service_record base_record(uint64_t origin) {
  tb_shadow_service_record r;
  memset(&r, 0, sizeof r);
  r.schema = 1;
  r.mode = TB_SHADOW_ONLY;
  r.decision = TB_SHADOW_ALLOWED;
  r.allowed = 1;
  r.order_submitted = 0;
  r.feature_abi = 1;
  r.reason_code = A4N_ACCEPT;
  r.origin = origin;
  r.generation = 1;
  r.quote_ms = origin * 60000ULL;
  r.key = (a4n_key){.instrument = 0, .regime = 2, .side = 0,
                    .horizon = 5, .action = 1};
  r.bid = 99.99;
  r.ask = 100.01;
  r.spread_bps = 2.0;
  r.decision_latency_us = 100.0;
  r.proposed_qty = 1.0;
  r.entry = 100.01;
  r.sl = 99.0;
  r.tp = 102.0;
  r.deadline_ms = (origin + 5) * 60000ULL;
  fill_fingerprint(r.fingerprint, 1);
  r.fingerprint_valid = 1;
  return r;
}

static tb_shadow_service_record rejected_record(uint64_t origin) {
  tb_shadow_service_record r = base_record(origin);
  r.decision = TB_SHADOW_REJECTED;
  r.allowed = 0;
  r.reason_code = A4N_REJECT;
  r.proposed_qty = 0;
  r.entry = 0;
  r.sl = 0;
  r.tp = 0;
  r.deadline_ms = 0;
  r.bid = 100.0;
  r.ask = 100.5;
  return r;
}

static tb_shadow_service_record frozen_record(uint64_t origin) {
  tb_shadow_service_record r = rejected_record(origin);
  r.decision = TB_SHADOW_FROZEN;
  r.reason_code = A4N_FLATTEN;
  r.frozen = 1;
  return r;
}

static void make_path(char *path, size_t size, const char *dir, const char *name) {
  int n = snprintf(path, size, "%s/%s", dir, name);
  assert(n > 0 && (size_t)n < size);
}

static unsigned char *read_file(const char *path, size_t *size) {
  FILE *f = fopen(path, "rb");
  assert(f);
  assert(fseek(f, 0, SEEK_END) == 0);
  long end = ftell(f);
  assert(end >= 0);
  assert(fseek(f, 0, SEEK_SET) == 0);
  *size = (size_t)end;
  unsigned char *data = malloc(*size ? *size : 1u);
  assert(data);
  assert(fread(data, 1, *size, f) == *size);
  assert(fclose(f) == 0);
  return data;
}

static void write_file(const char *path, const unsigned char *data, size_t size) {
  int fd = open(path, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600);
  assert(fd >= 0);
  size_t done = 0;
  while (done < size) {
    ssize_t n = write(fd, data + done, size - done);
    assert(n > 0);
    done += (size_t)n;
  }
  assert(close(fd) == 0);
}

static void test_create_append_duplicate_restart(const char *dir) {
  char path[512];
  make_path(path, sizeof path, dir, "basic.journal");
  tb_shadow_journal j;
  assert(tb_shadow_journal_open(path, &j) == 1);
  assert(j.sequence == 0 && j.decisions == 0);

  tb_shadow_decision_meta m1 = make_meta("basic", 14400);
  tb_shadow_decision_meta m2 = make_meta("basic", 14460);
  tb_shadow_decision_meta m3 = make_meta("basic", 14520);
  tb_shadow_service_record a = base_record(14400);
  tb_shadow_service_record r = rejected_record(14460);
  tb_shadow_service_record f = frozen_record(14520);
  tb_shadow_decision_entry saved;
  assert(tb_shadow_journal_append_decision(&j, &m1, &a, &saved) ==
         TB_SHADOW_JOURNAL_OK);
  assert(saved.sequence == 1 && saved.origin == 14400);
  assert(saved.record.mode == TB_SHADOW_ONLY && saved.record.order_submitted == 0);
  assert(saved.deadline_ms == (14400ULL + 5U) * 60000ULL);
  unsigned char head1[32];
  memcpy(head1, saved.record_hash, 32);
  assert(tb_shadow_journal_append_decision(&j, &m2, &r, &saved) ==
         TB_SHADOW_JOURNAL_OK);
  assert(saved.sequence == 2 && saved.record.decision == TB_SHADOW_REJECTED);
  assert(tb_shadow_journal_append_decision(&j, &m3, &f, &saved) ==
         TB_SHADOW_JOURNAL_OK);
  assert(saved.sequence == 3 && saved.record.frozen == 1);

  tb_shadow_decision_entry duplicate;
  assert(tb_shadow_journal_append_decision(&j, &m2, &r, &duplicate) ==
         TB_SHADOW_JOURNAL_DUPLICATE);
  assert(duplicate.sequence == 2 &&
         memcmp(duplicate.prev_hash, head1, 32) == 0);
  tb_shadow_service_record latency_variant = r;
  latency_variant.decision_latency_us += 5.0;
  assert(tb_shadow_journal_append_decision(&j, &m2, &latency_variant, &duplicate) ==
         TB_SHADOW_JOURNAL_DUPLICATE);
  assert(duplicate.record.decision_latency_us == r.decision_latency_us);
  assert(j.sequence == 3);
  tb_shadow_service_record conflict = r;
  conflict.bid = 100.1;
  assert(tb_shadow_journal_append_decision(&j, &m2, &conflict, NULL) ==
         TB_SHADOW_JOURNAL_ERROR);
  assert(tb_shadow_journal_append_decision(&j, &m1, &a, NULL) ==
         TB_SHADOW_JOURNAL_DUPLICATE);
  tb_shadow_decision_meta early = make_meta("early", 14400);
  tb_shadow_service_record early_record = rejected_record(14400);
  assert(tb_shadow_journal_append_decision(&j, &early, &early_record, NULL) ==
         TB_SHADOW_JOURNAL_ERROR); /* new decision cannot precede journal tail */
  assert(j.sequence == 3);
  assert(tb_shadow_journal_close(&j) == 1);
  assert(tb_shadow_journal_close(&j) == 1);

  tb_shadow_journal_summary summary;
  assert(tb_shadow_journal_verify(path, &summary) == 1);
  assert(summary.records == 3 && summary.decisions == 3 && summary.outcomes == 0);
  assert(summary.allowed == 1 && summary.rejected == 1 && summary.frozen == 1);
  assert(summary.last_sequence == 3 && summary.order_submitted_any == 0);
  assert(summary.model_qualified_any == 0 && summary.authentic_market_data_any == 0);

  assert(tb_shadow_journal_open(path, &j) == 1);
  assert(j.sequence == 3 && j.decisions == 3);
  tb_shadow_decision_meta m4 = make_meta("basic", 14580);
  tb_shadow_service_record r4 = rejected_record(14580);
  assert(tb_shadow_journal_append_decision(&j, &m4, &r4, &saved) ==
         TB_SHADOW_JOURNAL_OK);
  assert(saved.sequence == 4);
  tb_shadow_decision_meta flagged = make_meta("basic", 14640);
  flagged.model_qualified = 1;
  flagged.authentic_market_data = 1;
  tb_shadow_service_record flagged_record = base_record(14640);
  assert(tb_shadow_journal_append_decision(&j, &flagged, &flagged_record, &saved) ==
         TB_SHADOW_JOURNAL_OK);
  assert(saved.sequence == 5);
  assert(tb_shadow_journal_close(&j) == 1);
  assert(tb_shadow_journal_verify(path, &summary) == 1);
  assert(summary.records == 5 && summary.decisions == 5 && summary.rejected == 2);
  assert(summary.allowed == 2 && summary.model_qualified_any == 1 &&
         summary.authentic_market_data_any == 1 && summary.order_submitted_any == 0);
}

static void test_outcome_link_and_idempotency(const char *dir) {
  char path[512];
  make_path(path, sizeof path, dir, "outcomes.journal");
  tb_shadow_journal j;
  assert(tb_shadow_journal_open(path, &j) == 1);
  tb_shadow_decision_meta m = make_meta("outcomes", 14400);
  tb_shadow_service_record a = base_record(14400);
  tb_shadow_decision_entry decision;
  assert(tb_shadow_journal_append_decision(&j, &m, &a, &decision) ==
         TB_SHADOW_JOURNAL_OK);
  uint64_t outcome_ms = decision.deadline_ms + 1000ULL;
  assert(tb_shadow_journal_append_outcome(&j, 1, decision.deadline_ms - 1ULL,
                                          20001, 101.0, 10.0, NULL) ==
         TB_SHADOW_JOURNAL_ERROR);
  assert(tb_shadow_journal_append_outcome(&j, 1, a.quote_ms, 20001,
                                          101.0, 10.0, NULL) ==
         TB_SHADOW_JOURNAL_ERROR);
  assert(tb_shadow_journal_append_outcome(&j, 1, outcome_ms, 1,
                                          101.0, 10.0, NULL) ==
         TB_SHADOW_JOURNAL_ERROR);
  assert(tb_shadow_journal_append_outcome(&j, 99, outcome_ms, 20001,
                                          101.0, 10.0, NULL) ==
         TB_SHADOW_JOURNAL_ERROR);
  tb_shadow_outcome_entry outcome;
  assert(tb_shadow_journal_append_outcome(&j, 1, outcome_ms, 20001,
                                          101.0, 12.5, &outcome) ==
         TB_SHADOW_JOURNAL_OK);
  assert(outcome.sequence == 2 && outcome.decision_sequence == 1);
  assert(outcome.outcome_kind == TB_SHADOW_OUTCOME_HYPOTHETICAL);
  assert(outcome.outcome_ms == outcome_ms && outcome.outcome_net_bps == 12.5);
  tb_shadow_outcome_entry duplicate;
  assert(tb_shadow_journal_append_outcome(&j, 1, outcome_ms, 20001,
                                          101.0, 12.5, &duplicate) ==
         TB_SHADOW_JOURNAL_DUPLICATE);
  assert(duplicate.sequence == 2);
  assert(memcmp(duplicate.record_hash, outcome.record_hash, 32) == 0);
  assert(tb_shadow_journal_append_outcome(&j, 1, outcome_ms, 20001,
                                          101.1, 12.5, NULL) ==
         TB_SHADOW_JOURNAL_ERROR);
  assert(j.sequence == 2 && j.outcomes == 1);
  assert(tb_shadow_journal_close(&j) == 1);

  tb_shadow_journal_summary summary;
  assert(tb_shadow_journal_verify(path, &summary) == 1);
  assert(summary.records == 2 && summary.decisions == 1 &&
         summary.outcomes == 1 && summary.allowed == 1);
  assert(tb_shadow_journal_open(path, &j) == 1);
  assert(tb_shadow_journal_append_outcome(&j, 1, outcome_ms, 20001,
                                          101.0, 12.5, &duplicate) ==
         TB_SHADOW_JOURNAL_DUPLICATE);
  assert(tb_shadow_journal_append_outcome(&j, 1, outcome_ms, 20001,
                                          101.2, 12.5, NULL) ==
         TB_SHADOW_JOURNAL_ERROR);
  assert(tb_shadow_journal_close(&j) == 1);
}

static void test_invalid_records_refused(const char *dir) {
  char path[512];
  make_path(path, sizeof path, dir, "invalid.journal");
  tb_shadow_journal j;
  assert(tb_shadow_journal_open(path, &j) == 1);
  tb_shadow_decision_meta meta = make_meta("invalid", 14400);
  tb_shadow_service_record good = base_record(14400);
  tb_shadow_service_record bad;

  bad = good; bad.order_submitted = 1;
  assert(tb_shadow_journal_append_decision(&j, &meta, &bad, NULL) ==
         TB_SHADOW_JOURNAL_ERROR);
  bad = good; bad.mode = 2;
  assert(tb_shadow_journal_append_decision(&j, &meta, &bad, NULL) ==
         TB_SHADOW_JOURNAL_ERROR);
  bad = good; bad.allowed = 0;
  assert(tb_shadow_journal_append_decision(&j, &meta, &bad, NULL) ==
         TB_SHADOW_JOURNAL_ERROR);
  bad = good; bad.deadline_ms += 1;
  assert(tb_shadow_journal_append_decision(&j, &meta, &bad, NULL) ==
         TB_SHADOW_JOURNAL_ERROR);
  bad = good; bad.sl = bad.entry;
  assert(tb_shadow_journal_append_decision(&j, &meta, &bad, NULL) ==
         TB_SHADOW_JOURNAL_ERROR);
  bad = good; bad.proposed_qty = 0;
  assert(tb_shadow_journal_append_decision(&j, &meta, &bad, NULL) ==
         TB_SHADOW_JOURNAL_ERROR);
  bad = good; bad.feature_abi = 2;
  assert(tb_shadow_journal_append_decision(&j, &meta, &bad, NULL) ==
         TB_SHADOW_JOURNAL_ERROR);
  bad = good; bad.reason_code = A4N_REJECT;
  assert(tb_shadow_journal_append_decision(&j, &meta, &bad, NULL) ==
         TB_SHADOW_JOURNAL_ERROR);
  bad = good; memset(bad.fingerprint, 0, 32);
  assert(tb_shadow_journal_append_decision(&j, &meta, &bad, NULL) ==
         TB_SHADOW_JOURNAL_ERROR);
  bad = good; bad.quote_ms = (bad.origin + 1ULL) * 60000ULL;
  assert(tb_shadow_journal_append_decision(&j, &meta, &bad, NULL) ==
         TB_SHADOW_JOURNAL_ERROR);
  bad = good; bad.bid = NAN;
  assert(tb_shadow_journal_append_decision(&j, &meta, &bad, NULL) ==
         TB_SHADOW_JOURNAL_ERROR);
  bad = good; bad.generation = 0;
  assert(tb_shadow_journal_append_decision(&j, &meta, &bad, NULL) ==
         TB_SHADOW_JOURNAL_ERROR);
  bad = rejected_record(14400); bad.entry = 1.0;
  assert(tb_shadow_journal_append_decision(&j, &meta, &bad, NULL) ==
         TB_SHADOW_JOURNAL_ERROR);
  tb_shadow_decision_meta bad_meta = meta;
  memset(bad_meta.data_manifest_sha256, 0, 32);
  assert(tb_shadow_journal_append_decision(&j, &bad_meta, &good, NULL) ==
         TB_SHADOW_JOURNAL_ERROR);
  bad_meta = meta; bad_meta.model_qualified = 2;
  assert(tb_shadow_journal_append_decision(&j, &bad_meta, &good, NULL) ==
         TB_SHADOW_JOURNAL_ERROR);
  assert(j.sequence == 0);
  assert(tb_shadow_journal_close(&j) == 1);

  tb_shadow_journal_summary summary;
  assert(tb_shadow_journal_verify(path, &summary) == 1);
  assert(summary.records == 0 && summary.decisions == 0);
  char missing[512];
  make_path(missing, sizeof missing, dir, "missing.journal");
  assert(tb_shadow_journal_verify(missing, NULL) == 0);
}

static void test_corruption_concurrency_and_external_head(const char *dir) {
  char path[512], copy_path[512], link_path[512];
  make_path(path, sizeof path, dir, "integrity.journal");
  make_path(copy_path, sizeof copy_path, dir, "corrupt.journal");
  make_path(link_path, sizeof link_path, dir, "link.journal");
  tb_shadow_journal j;
  assert(tb_shadow_journal_open(path, &j) == 1);
  tb_shadow_decision_meta m1 = make_meta("integrity", 14400);
  tb_shadow_decision_meta m2 = make_meta("integrity", 14460);
  tb_shadow_service_record a = base_record(14400);
  tb_shadow_service_record r = rejected_record(14460);
  tb_shadow_decision_entry saved;
  assert(tb_shadow_journal_append_decision(&j, &m1, &a, &saved) ==
         TB_SHADOW_JOURNAL_OK);
  assert(tb_shadow_journal_append_decision(&j, &m2, &r, &saved) ==
         TB_SHADOW_JOURNAL_OK);
  assert(tb_shadow_journal_append_outcome(&j, 1, (14405ULL * 60000ULL) + 1000ULL,
                                          20000, 101.0, 5.0, NULL) ==
         TB_SHADOW_JOURNAL_OK);
  tb_shadow_journal second;
  assert(tb_shadow_journal_open(path, &second) == 0); /* exclusive writer */
  assert(tb_shadow_journal_close(&j) == 1);
  assert(tb_shadow_journal_open(path, &second) == 1);
  assert(tb_shadow_journal_close(&second) == 1);

  size_t size = 0;
  unsigned char *bytes = read_file(path, &size);
  assert(size == 16u + 3u * TB_SHADOW_JOURNAL_RECORD_BYTES);
  tb_shadow_journal_summary trusted;
  assert(tb_shadow_journal_verify(path, &trusted) == 1);

  unsigned char *damaged = malloc(size);
  assert(damaged);
  memcpy(damaged, bytes, size);
  damaged[16u + 128u] ^= 1u; /* mutate bid in the first record */
  write_file(copy_path, damaged, size);
  assert(tb_shadow_journal_verify(copy_path, NULL) == 0);
  assert(tb_shadow_journal_open(copy_path, &second) == 0);

  memcpy(damaged, bytes, size);
  damaged[16u + 480u] ^= 1u; /* mutate prev hash */
  write_file(copy_path, damaged, size);
  assert(tb_shadow_journal_verify(copy_path, NULL) == 0);
  assert(tb_shadow_journal_open(copy_path, &second) == 0);

  write_file(copy_path, bytes, size - 1u);
  assert(tb_shadow_journal_verify(copy_path, NULL) == 0);
  assert(tb_shadow_journal_open(copy_path, &second) == 0);

  memcpy(damaged, bytes, size);
  memcpy(damaged + 16u + 544u, damaged + 16u, 544u); /* replay record 1 as 2 */
  write_file(copy_path, damaged, size);
  assert(tb_shadow_journal_verify(copy_path, NULL) == 0);
  assert(tb_shadow_journal_open(copy_path, &second) == 0);

  memcpy(damaged, bytes, size);
  damaged[0] = 'X';
  write_file(copy_path, damaged, size);
  assert(tb_shadow_journal_verify(copy_path, NULL) == 0);
  assert(tb_shadow_journal_open(copy_path, &second) == 0);

  /* A valid prefix is a rollback; an independently retained head detects it. */
  write_file(copy_path, bytes, 16u + 544u);
  tb_shadow_journal_summary rolled_back;
  assert(tb_shadow_journal_verify(copy_path, &rolled_back) == 1);
  assert(rolled_back.records == 1 && rolled_back.last_sequence == 1);
  assert(memcmp(rolled_back.head_hash, trusted.head_hash, 32) != 0);

  write_file(copy_path, bytes, 0);
  assert(tb_shadow_journal_verify(copy_path, NULL) == 0);
  assert(tb_shadow_journal_open(copy_path, &second) == 0);
  size_t zero_size = 0;
  unsigned char *zero_data = read_file(copy_path, &zero_size);
  assert(zero_size == 0);
  free(zero_data);

  assert(symlink(path, link_path) == 0);
  assert(tb_shadow_journal_verify(link_path, NULL) == 0);
  assert(tb_shadow_journal_open(link_path, &second) == 0);
  assert(unlink(link_path) == 0);

  /* External mutation after open is detected by the size check. */
  assert(tb_shadow_journal_open(copy_path, &second) == 0);
  write_file(copy_path, bytes, size);
  assert(tb_shadow_journal_open(copy_path, &second) == 1);
  int extra = open(copy_path, O_WRONLY | O_APPEND | O_CLOEXEC);
  assert(extra >= 0);
  assert(write(extra, "x", 1) == 1);
  assert(close(extra) == 0);
  tb_shadow_decision_meta m3 = make_meta("integrity", 14520);
  tb_shadow_service_record r3 = rejected_record(14520);
  assert(tb_shadow_journal_append_decision(&second, &m3, &r3, NULL) ==
         TB_SHADOW_JOURNAL_ERROR);
  assert(tb_shadow_journal_close(&second) == 1);
  assert(tb_shadow_journal_verify(copy_path, NULL) == 0);

  free(damaged);
  free(bytes);
}

int main(void) {
  char dir[] = "/tmp/tbshjXXXXXX";
  assert(mkdtemp(dir) != NULL);
  test_create_append_duplicate_restart(dir);
  test_outcome_link_and_idempotency(dir);
  test_invalid_records_refused(dir);
  test_corruption_concurrency_and_external_head(dir);
  char path[512];
  const char *names[] = {
    "basic.journal", "outcomes.journal", "invalid.journal",
    "integrity.journal", "corrupt.journal"
  };
  for (size_t i = 0; i < sizeof names / sizeof names[0]; i++) {
    make_path(path, sizeof path, dir, names[i]);
    (void)unlink(path);
  }
  assert(rmdir(dir) == 0);
  puts("M10 shadow journal PASS: durable hash chain, outcomes, corruption and rollback detection");
  return 0;
}
