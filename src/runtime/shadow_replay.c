#define _POSIX_C_SOURCE 200809L
#include "trading_bot/shadow_replay.h"
#include "trading_bot/observation.h"
#include "trading_bot/quote_stream.h"
#include "observed_shadow.h"

#include <errno.h>
#include <fcntl.h>
#include <math.h>
#include <openssl/evp.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#define PLAN_MAX_BYTES 65536u
#define PENDING_MAX 256u
#define PLAN_REQUIRED_BITS 22u

typedef struct {
  uint64_t decision_seq, decision_quote_seq, due_ms;
  double entry;
  int direction;
  unsigned allowed;
} pending_outcome;

typedef struct {
  unsigned char buf[4096];
  size_t n;
  int ok;
} hash_builder;

static void hb_bytes(hash_builder *hb, const void *data, size_t n) {
  if (!hb->ok || n > sizeof hb->buf - hb->n) {
    hb->ok = 0;
    return;
  }
  memcpy(hb->buf + hb->n, data, n);
  hb->n += n;
}

static void hb_u32(hash_builder *hb, uint32_t v) {
  unsigned char b[4];
  for (unsigned i = 0; i < 4; i++) b[i] = (unsigned char)(v >> (8u * i));
  hb_bytes(hb, b, sizeof b);
}

static void hb_u64(hash_builder *hb, uint64_t v) {
  unsigned char b[8];
  for (unsigned i = 0; i < 8; i++) b[i] = (unsigned char)(v >> (8u * i));
  hb_bytes(hb, b, sizeof b);
}

static void hb_double(hash_builder *hb, double value) {
  uint64_t bits = 0;
  memcpy(&bits, &value, sizeof bits);
  hb_u64(hb, bits);
}

static int digest_memory(const unsigned char *data, size_t size,
                         unsigned char out[32]) {
  EVP_MD_CTX *ctx = EVP_MD_CTX_new();
  if (!ctx) return 0;
  unsigned length = 0;
  int ok = EVP_DigestInit_ex(ctx, EVP_sha256(), NULL) == 1 &&
           (size == 0 || EVP_DigestUpdate(ctx, data, size) == 1) &&
           EVP_DigestFinal_ex(ctx, out, &length) == 1 &&
           length == 32u;
  EVP_MD_CTX_free(ctx);
  return ok;
}

static int hash_nonzero(const unsigned char hash[32]) {
  unsigned char acc = 0;
  for (unsigned i = 0; i < 32; i++) acc |= hash[i];
  return acc != 0;
}

static int read_small_file(const char *path, size_t max_size,
                           char **out, size_t *out_size) {
  if (!path || !*path || !out || !out_size) return 0;
  int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
  if (fd < 0) return 0;
  struct stat st;
  if (fstat(fd, &st) != 0 || !S_ISREG(st.st_mode) || st.st_size <= 0 ||
      (uint64_t)st.st_size > max_size) {
    (void)close(fd);
    return 0;
  }
  size_t size = (size_t)st.st_size;
  char *data = malloc(size + 1u);
  if (!data) {
    (void)close(fd);
    return 0;
  }
  size_t done = 0;
  while (done < size) {
    ssize_t n = read(fd, data + done, size - done);
    if (n < 0 && errno == EINTR) continue;
    if (n <= 0) {
      free(data);
      (void)close(fd);
      return 0;
    }
    done += (size_t)n;
  }
  data[size] = '\0';
  (void)close(fd);
  *out = data;
  *out_size = size;
  return 1;
}

static int hash_fd(int fd, unsigned char out[32]) {
  EVP_MD_CTX *ctx = EVP_MD_CTX_new();
  int ok = ctx && EVP_DigestInit_ex(ctx, EVP_sha256(), NULL) == 1;
  unsigned char buf[8192];
  while (ok) {
    ssize_t n = read(fd, buf, sizeof buf);
    if (n < 0 && errno == EINTR) continue;
    if (n < 0) {
      ok = 0;
      break;
    }
    if (n == 0) break;
    if (EVP_DigestUpdate(ctx, buf, (size_t)n) != 1) ok = 0;
  }
  unsigned length = 0;
  if (ok && (EVP_DigestFinal_ex(ctx, out, &length) != 1 || length != 32u))
    ok = 0;
  if (ctx) EVP_MD_CTX_free(ctx);
  return ok;
}

int tb_shadow_replay_sha256_file(const char *path, unsigned char out[32]) {
  if (!path || !*path || !out) return 0;
  int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
  if (fd < 0) return 0;
  struct stat st;
  if (fstat(fd, &st) != 0 || !S_ISREG(st.st_mode) || st.st_size < 0) {
    (void)close(fd);
    return 0;
  }
  int ok = hash_fd(fd, out);
  (void)close(fd);
  return ok;
}

static char *trim(char *s) {
  while (*s == ' ' || *s == '\t' || *s == '\r') s++;
  char *end = s + strlen(s);
  while (end > s && (end[-1] == ' ' || end[-1] == '\t' || end[-1] == '\r'))
    *--end = '\0';
  return s;
}

static int parse_u64(const char *s, uint64_t *out) {
  if (!s || !*s || !out) return 0;
  for (const char *p = s; *p; p++)
    if (*p < '0' || *p > '9') return 0;
  errno = 0;
  char *end = NULL;
  unsigned long long v = strtoull(s, &end, 10);
  if (errno != 0 || !end || *end != '\0') return 0;
  *out = (uint64_t)v;
  return 1;
}

static int parse_u32(const char *s, uint32_t *out) {
  uint64_t v = 0;
  if (!parse_u64(s, &v) || v > UINT32_MAX || !out) return 0;
  *out = (uint32_t)v;
  return 1;
}

static int parse_double(const char *s, double *out) {
  if (!s || !*s || !out) return 0;
  errno = 0;
  char *end = NULL;
  double v = strtod(s, &end);
  if (errno != 0 || !end || *end != '\0' || !isfinite(v)) return 0;
  *out = v;
  return 1;
}

static int hex_nibble(char c) {
  if (c >= '0' && c <= '9') return c - '0';
  if (c >= 'a' && c <= 'f') return c - 'a' + 10;
  if (c >= 'A' && c <= 'F') return c - 'A' + 10;
  return -1;
}

static int parse_hex32(const char *s, unsigned char out[32]) {
  if (!s || strlen(s) != 64u || !out) return 0;
  for (unsigned i = 0; i < 32; i++) {
    int hi = hex_nibble(s[2u * i]);
    int lo = hex_nibble(s[2u * i + 1u]);
    if (hi < 0 || lo < 0) return 0;
    out[i] = (unsigned char)((hi << 4) | lo);
  }
  return 1;
}

static int next_token(const char **cursor, char *out, size_t cap) {
  const char *p = *cursor;
  while (*p == ' ' || *p == '\t') p++;
  if (!*p) return 0;
  const char *start = p;
  while (*p && *p != ' ' && *p != '\t') p++;
  size_t n = (size_t)(p - start);
  if (!n || n >= cap) return 0;
  memcpy(out, start, n);
  out[n] = '\0';
  *cursor = p;
  return 1;
}

static int parse_two_u64(const char *s, uint64_t *a, uint64_t *b) {
  char first[64], second[64], extra[64];
  const char *cursor = s;
  if (!next_token(&cursor, first, sizeof first) ||
      !next_token(&cursor, second, sizeof second) ||
      next_token(&cursor, extra, sizeof extra)) return 0;
  return parse_u64(first, a) && parse_u64(second, b);
}

static int set_once(unsigned *mask, unsigned bit) {
  if (*mask & (1u << bit)) return 0;
  *mask |= 1u << bit;
  return 1;
}

static int plan_semantics_ok(const tb_shadow_replay_plan *plan) {
  if (!plan || plan->start_minute >= plan->end_minute ||
      plan->end_minute > UINT64_MAX / 60000ULL - 61ULL) return 0;
  if (plan->bar_basis > TB_QSEQ_MID) return 0;
  if (!a4n_key_ok(plan->key) ||
      (plan->key.instrument < 2 && plan->key.regime != 2)) return 0;
  if (!plan->min_contiguous || !plan->max_quote_age_ms ||
      !plan->evidence_ttl_min) return 0;
  if (!(isfinite(plan->contract.multiplier) && plan->contract.multiplier > 0) ||
      !(isfinite(plan->contract.leverage) && plan->contract.leverage >= 1 &&
        plan->contract.leverage <= 100 &&
        plan->contract.leverage == floor(plan->contract.leverage)) ||
      (plan->key.instrument < 2 && plan->contract.leverage > 20) ||
      !(isfinite(plan->contract.min_qty) && plan->contract.min_qty > 0) ||
      !(isfinite(plan->contract.step) && plan->contract.step > 0) ||
      !(isfinite(plan->contract.fee_bps) && plan->contract.fee_bps >= 0) ||
      !(isfinite(plan->contract.slip_bps) && plan->contract.slip_bps >= 0))
    return 0;
  if (!plan->session_count ||
      plan->session_count > TB_SHADOW_REPLAY_MAX_SESSIONS) return 0;
  uint64_t last = 0;
  int overlaps = 0;
  for (uint64_t i = 0; i < plan->session_count; i++) {
    tb_open_interval s = plan->sessions[i];
    if (s.start >= s.end || s.start < last ||
        s.end > UINT64_MAX / 60000ULL) return 0;
    last = s.end;
    if (s.end > plan->start_minute && s.start <= plan->end_minute) overlaps = 1;
  }
  if (!overlaps || !hash_nonzero(plan->data_manifest_sha256)) return 0;
  return 1;
}

int tb_shadow_replay_load_plan(const char *path, tb_shadow_replay_plan *out) {
  if (!path || !out) return 0;
  memset(out, 0, sizeof *out);
  char *text = NULL;
  size_t size = 0;
  if (!read_small_file(path, PLAN_MAX_BYTES, &text, &size)) return 0;
  if (memchr(text, '\0', size) != NULL) {
    free(text);
    return 0;
  }
  if (!digest_memory((const unsigned char *)text, size, out->plan_sha256)) {
    free(text);
    return 0;
  }
  unsigned mask = 0;
  int first = 1;
  char *cursor = text;
  while (*cursor) {
    char *newline = strchr(cursor, '\n');
    if (newline) *newline = '\0';
    char *line = trim(cursor);
    if (*line && *line != '#') {
      if (first) {
        if (strcmp(line, "TBSHPLAN1") != 0) {
          free(text);
          return 0;
        }
        first = 0;
      } else {
        char *eq = strchr(line, '=');
        if (!eq) {
          free(text);
          return 0;
        }
        *eq = '\0';
        char *key = trim(line);
        char *value = trim(eq + 1);
        if (!*key || !*value) {
          free(text);
          return 0;
        }
        uint64_t u = 0;
        uint32_t u32 = 0;
        if (strcmp(key, "start") == 0) {
          if (!set_once(&mask, 0) || !parse_u64(value, &out->start_minute))
            goto invalid;
        } else if (strcmp(key, "end") == 0) {
          if (!set_once(&mask, 1) || !parse_u64(value, &out->end_minute))
            goto invalid;
        } else if (strcmp(key, "bar_basis") == 0) {
          if (!set_once(&mask, 2)) goto invalid;
          if (strcmp(value, "bid") == 0) out->bar_basis = TB_QSEQ_BID;
          else if (strcmp(value, "ask") == 0) out->bar_basis = TB_QSEQ_ASK;
          else if (strcmp(value, "mid") == 0) out->bar_basis = TB_QSEQ_MID;
          else goto invalid;
        } else if (strcmp(key, "provider_id") == 0) {
          if (!set_once(&mask, 3) || !parse_u32(value, &out->provider_id))
            goto invalid;
        } else if (strcmp(key, "feed_id") == 0) {
          if (!set_once(&mask, 4) || !parse_u32(value, &out->feed_id))
            goto invalid;
        } else if (strcmp(key, "instrument_id") == 0) {
          if (!set_once(&mask, 5) || !parse_u32(value, &out->instrument_id))
            goto invalid;
        } else if (strcmp(key, "market_type_id") == 0) {
          if (!set_once(&mask, 6) || !parse_u32(value, &out->market_type_id))
            goto invalid;
        } else if (strcmp(key, "key_instrument") == 0) {
          if (!set_once(&mask, 7) || !parse_u32(value, &u32)) goto invalid;
          out->key.instrument = u32;
        } else if (strcmp(key, "key_regime") == 0) {
          if (!set_once(&mask, 8) || !parse_u32(value, &u32)) goto invalid;
          out->key.regime = u32;
        } else if (strcmp(key, "key_side") == 0) {
          if (!set_once(&mask, 9) || !parse_u32(value, &u32)) goto invalid;
          out->key.side = u32;
        } else if (strcmp(key, "key_horizon") == 0) {
          if (!set_once(&mask, 10) || !parse_u32(value, &u32)) goto invalid;
          out->key.horizon = u32;
        } else if (strcmp(key, "key_action") == 0) {
          if (!set_once(&mask, 11) || !parse_u32(value, &u32)) goto invalid;
          out->key.action = u32;
        } else if (strcmp(key, "min_contiguous") == 0) {
          if (!set_once(&mask, 12) || !parse_u32(value, &out->min_contiguous))
            goto invalid;
        } else if (strcmp(key, "max_quote_age_ms") == 0) {
          if (!set_once(&mask, 13) || !parse_u64(value, &out->max_quote_age_ms))
            goto invalid;
        } else if (strcmp(key, "evidence_ttl_min") == 0) {
          if (!set_once(&mask, 14) || !parse_u64(value, &out->evidence_ttl_min))
            goto invalid;
        } else if (strcmp(key, "multiplier") == 0) {
          if (!set_once(&mask, 15) || !parse_double(value, &out->contract.multiplier))
            goto invalid;
        } else if (strcmp(key, "leverage") == 0) {
          if (!set_once(&mask, 16) || !parse_u64(value, &u) || u < 1 || u > 100)
            goto invalid;
          out->contract.leverage = (double)u;
        } else if (strcmp(key, "min_qty") == 0) {
          if (!set_once(&mask, 17) || !parse_double(value, &out->contract.min_qty))
            goto invalid;
        } else if (strcmp(key, "step") == 0) {
          if (!set_once(&mask, 18) || !parse_double(value, &out->contract.step))
            goto invalid;
        } else if (strcmp(key, "fee_bps") == 0) {
          if (!set_once(&mask, 19) || !parse_double(value, &out->contract.fee_bps))
            goto invalid;
        } else if (strcmp(key, "slip_bps") == 0) {
          if (!set_once(&mask, 20) || !parse_double(value, &out->contract.slip_bps))
            goto invalid;
        } else if (strcmp(key, "data_manifest_sha256") == 0) {
          if (!set_once(&mask, 21) ||
              !parse_hex32(value, out->data_manifest_sha256)) goto invalid;
        } else if (strcmp(key, "session") == 0) {
          if (out->session_count >= TB_SHADOW_REPLAY_MAX_SESSIONS) goto invalid;
          uint64_t a = 0, b = 0;
          if (!parse_two_u64(value, &a, &b) || a >= b) goto invalid;
          out->sessions[out->session_count++] = (tb_open_interval){a, b};
        } else {
          goto invalid;
        }
      }
    }
    if (!newline) break;
    cursor = newline + 1;
  }
  free(text);
  if (first || mask != (1u << PLAN_REQUIRED_BITS) - 1u ||
      !plan_semantics_ok(out)) return 0;
  return 1;
invalid:
  free(text);
  memset(out, 0, sizeof *out);
  return 0;
}

static int build_hashes(const tb_shadow_replay_plan *plan,
                        unsigned char model_sha[32],
                        unsigned char policy_sha[32],
                        unsigned char config_sha[32],
                        unsigned char session_sha[32]) {
  hash_builder hb;
  memset(&hb, 0, sizeof hb);
  hb.ok = 1;
  hb_bytes(&hb, "TBSHMOD1", 8);
  hb_u32(&hb, a4n_id(plan->key));
  hb_u64(&hb, 1u);
  hb_u64(&hb, 60u);
  hb_u64(&hb, 120u);
  hb_double(&hb, 1.0);
  hb_double(&hb, 0.05);
  if (!hb.ok || !digest_memory(hb.buf, hb.n, model_sha)) return 0;

  memset(&hb, 0, sizeof hb);
  hb.ok = 1;
  hb_bytes(&hb, "TBSHPOL1", 8);
  hb_u32(&hb, plan->min_contiguous);
  hb_u64(&hb, plan->max_quote_age_ms);
  hb_u64(&hb, plan->evidence_ttl_min);
  hb_double(&hb, 0.5);
  hb_double(&hb, 0.01);
  if (!hb.ok || !digest_memory(hb.buf, hb.n, policy_sha)) return 0;

  memset(&hb, 0, sizeof hb);
  hb.ok = 1;
  hb_bytes(&hb, "TBSHCFG1", 8);
  hb_u64(&hb, plan->start_minute);
  hb_u64(&hb, plan->end_minute);
  hb_u32(&hb, plan->bar_basis);
  hb_u32(&hb, plan->provider_id);
  hb_u32(&hb, plan->feed_id);
  hb_u32(&hb, plan->instrument_id);
  hb_u32(&hb, plan->market_type_id);
  hb_u32(&hb, plan->key.instrument);
  hb_u32(&hb, plan->key.regime);
  hb_u32(&hb, plan->key.side);
  hb_u32(&hb, plan->key.horizon);
  hb_u32(&hb, plan->key.action);
  hb_u32(&hb, plan->min_contiguous);
  hb_u64(&hb, plan->max_quote_age_ms);
  hb_u64(&hb, plan->evidence_ttl_min);
  hb_double(&hb, plan->contract.multiplier);
  hb_double(&hb, plan->contract.leverage);
  hb_double(&hb, plan->contract.min_qty);
  hb_double(&hb, plan->contract.step);
  hb_double(&hb, plan->contract.fee_bps);
  hb_double(&hb, plan->contract.slip_bps);
  hb_u32(&hb, (uint32_t)plan->session_count);
  for (uint64_t i = 0; i < plan->session_count; i++) {
    hb_u64(&hb, plan->sessions[i].start);
    hb_u64(&hb, plan->sessions[i].end);
  }
  hb_bytes(&hb, plan->data_manifest_sha256, 32);
  if (!hb.ok || !digest_memory(hb.buf, hb.n, config_sha)) return 0;

  memset(&hb, 0, sizeof hb);
  hb.ok = 1;
  hb_bytes(&hb, "TBSHSES1", 8);
  hb_u32(&hb, plan->provider_id);
  hb_u32(&hb, plan->feed_id);
  hb_u32(&hb, plan->instrument_id);
  hb_u32(&hb, plan->market_type_id);
  hb_u32(&hb, (uint32_t)plan->session_count);
  for (uint64_t i = 0; i < plan->session_count; i++) {
    hb_u64(&hb, plan->sessions[i].start);
    hb_u64(&hb, plan->sessions[i].end);
  }
  hb_bytes(&hb, plan->data_manifest_sha256, 32);
  if (!hb.ok || !digest_memory(hb.buf, hb.n, session_sha)) return 0;
  return 1;
}

static int session_end_at(const tb_shadow_replay_plan *plan, uint64_t origin,
                          uint64_t *session_end) {
  for (uint64_t i = 0; i < plan->session_count; i++) {
    if (plan->sessions[i].start <= origin && origin < plan->sessions[i].end) {
      *session_end = plan->sessions[i].end;
      return 1;
    }
  }
  return 0;
}

static void fixture_model(a4n_key key, a4g_model *model) {
  memset(model, 0, sizeof *model);
  model->id = a4n_id(key);
  model->generation = 1;
  model->fit_end = 60;
  model->qualified_end = 120;
  for (unsigned i = 0; i < A4G_FEATURES; i++) model->scale[i] = 1.0;
  model->w[A4N_PARAMS - 1] = 0.05;
  model->ready = 1;
}

int tb_shadow_replay_tbq(const tb_shadow_replay_plan *plan,
                         const char *stream_path,
                         const char *journal_path,
                         tb_shadow_replay_summary *summary) {
  if (!summary) return TB_SHADOW_REPLAY_INVALID;
  memset(summary, 0, sizeof *summary);
  summary->status = TB_SHADOW_REPLAY_INVALID;
  if (!plan || !stream_path || !journal_path || !plan_semantics_ok(plan))
    return TB_SHADOW_REPLAY_INVALID;
  int stream_fd = open(stream_path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
  if (stream_fd < 0) return TB_SHADOW_REPLAY_INVALID;
  struct stat stream_st;
  if (fstat(stream_fd, &stream_st) != 0 || !S_ISREG(stream_st.st_mode) ||
      stream_st.st_size < 8) {
    (void)close(stream_fd);
    return TB_SHADOW_REPLAY_INVALID;
  }
  if (!hash_fd(stream_fd, summary->stream_sha256) ||
      memcmp(summary->stream_sha256, plan->data_manifest_sha256, 32) != 0 ||
      lseek(stream_fd, 0, SEEK_SET) != 0) {
    (void)close(stream_fd);
    return TB_SHADOW_REPLAY_INVALID;
  }
  summary->provider_id = plan->provider_id;
  summary->feed_id = plan->feed_id;
  summary->instrument_id = plan->instrument_id;
  summary->market_type_id = plan->market_type_id;
  summary->key = plan->key;
  memcpy(summary->plan_sha256, plan->plan_sha256, 32);
  if (!build_hashes(plan, summary->model_sha256, summary->policy_sha256,
                    summary->config_sha256, summary->session_scope_sha256)) {
    (void)close(stream_fd);
    return TB_SHADOW_REPLAY_INVALID;
  }

  FILE *stream = fdopen(stream_fd, "rb");
  if (!stream) {
    (void)close(stream_fd);
    return TB_SHADOW_REPLAY_INVALID;
  }
  tb_qseq_reader reader;
  tb_shadow_journal journal;
  memset(&journal, 0, sizeof journal);
  journal.fd = -1;
  if (!tb_qseq_open(&reader, stream)) {
    (void)fclose(stream);
    return TB_SHADOW_REPLAY_INVALID;
  }
  if (!tb_shadow_journal_open(journal_path, &journal)) {
    (void)fclose(stream);
    return TB_SHADOW_REPLAY_INVALID;
  }
  uint64_t end_plus_one = plan->end_minute + 1u;
  tb_tick_m1 m1;
  if (!tb_tick_m1_init(&m1, plan->sessions, (size_t)plan->session_count,
                       plan->start_minute, end_plus_one, plan->bar_basis))
    goto invalid;

  tb_observer observer;
  memset(&observer, 0, sizeof observer);
  a4j admission;
  memset(&admission, 0, sizeof admission);
  admission.fd = 0; /* in-memory read-only admission gate; never appended */
  admission.blocked = 0;
  a4g_model model;
  fixture_model(plan->key, &model);
  pending_outcome pending[PENDING_MAX];
  size_t pending_count = 0;
  tb_shadow_decision_meta meta;
  memset(&meta, 0, sizeof meta);
  meta.provider_id = plan->provider_id;
  meta.feed_id = plan->feed_id;
  meta.instrument_id = plan->instrument_id;
  meta.market_type_id = plan->market_type_id;
  memcpy(meta.data_manifest_sha256, plan->data_manifest_sha256, 32);
  memcpy(meta.model_sha256, summary->model_sha256, 32);
  memcpy(meta.policy_sha256, summary->policy_sha256, 32);
  memcpy(meta.config_sha256, summary->config_sha256, 32);
  memcpy(meta.session_scope_sha256, summary->session_scope_sha256, 32);
  meta.model_qualified = 0;
  meta.authentic_market_data = 0;

  int rc = TB_QSEQ_ROW;
  int saw_end = 0;
  tb_qseq_row row;
  while ((rc = tb_qseq_next(&reader, &row)) == TB_QSEQ_ROW) {
    uint64_t minute = row.quote.timestamp_ms / 60000ULL;
    if (minute < plan->start_minute || minute > plan->end_minute) goto invalid;
    if (minute == plan->end_minute) saw_end = 1;

    size_t keep = 0;
    for (size_t i = 0; i < pending_count; i++) {
      pending_outcome p = pending[i];
      if (p.due_ms <= row.quote.timestamp_ms &&
          row.sequence > p.decision_quote_seq) {
        double exit_price = p.direction > 0 ? row.quote.bid : row.quote.ask;
        if (!p.allowed) exit_price = 0.5 * (row.quote.bid + row.quote.ask);
        if (!(isfinite(exit_price) && exit_price > 0 && p.entry > 0))
          goto invalid;
        double gross = 10000.0 * (double)p.direction *
                       (exit_price - p.entry) / p.entry;
        double net = p.allowed
          ? gross - 2.0 * (plan->contract.fee_bps + plan->contract.slip_bps)
          : gross;
        if (!isfinite(net)) goto invalid;
        tb_shadow_outcome_entry saved_outcome;
        int orc = tb_shadow_journal_append_outcome(
          &journal, p.decision_seq, row.quote.timestamp_ms, row.sequence,
          exit_price, net, &saved_outcome);
        if (orc == TB_SHADOW_JOURNAL_ERROR) goto invalid;
        summary->outcomes++;
      } else {
        if (keep != i) pending[keep] = p;
        keep++;
      }
    }
    pending_count = keep;

    tb_bar bar;
    int mrc = tb_tick_m1_push(&m1, &row, &bar);
    if (mrc == TB_M1_ERROR) goto invalid;
    if (mrc == TB_M1_BAR) {
      uint64_t origin = bar.t;
      if (origin <= plan->start_minute || origin > plan->end_minute) goto invalid;
      if (!tb_observer_push(&observer, bar, origin)) goto invalid;
      summary->bars++;
      summary->completed_origin = origin;
      if (minute == origin && origin % 60u == 0u) {
        a4b_snapshot snapshot;
        tb_bar bars61[61];
        if (!tb_observer_bars(&observer, 60, bars61, 61) ||
            !tb_observed_snapshot(&observer, plan->min_contiguous, &snapshot)) {
          summary->warmup_skips++;
        } else {
          summary->eligible_origins++;
          a4g_node evidence;
          memset(&evidence, 0, sizeof evidence);
          evidence.e.key = plan->key;
          evidence.e.asof = origin - 1u;
          evidence.e.count = 30;
          evidence.e.verified = 1;
          evidence.e.min_p = 0.5;
          evidence.e.min_net = 0.01;
          (void)tb_shadow_service_fingerprint(&observer, plan->min_contiguous,
                                              plan->key, evidence.fp);
          uint64_t session_end = 0;
          if (!session_end_at(plan, origin, &session_end)) goto invalid;
          a4p_account account;
          memset(&account, 0, sizeof account);
          account.equity = 10000.0;
          account.free_margin = 10000.0;
          account.asof = origin;
          account.session_end = session_end;
          account.reconciled = 1;
          a4p_policy policy;
          memset(&policy, 0, sizeof policy);
          policy.total_margin_fraction = 0.35;
          policy.total_risk_fraction = 0.02;
          policy.trade_risk_fraction = 0.01;
          policy.score_asof = origin - 1u;
          tb_shadow_service_request request;
          memset(&request, 0, sizeof request);
          request.mode = TB_SHADOW_ONLY;
          request.observer = &observer;
          request.min_contiguous = plan->min_contiguous;
          request.journal = &admission;
          request.model = &model;
          request.key = plan->key;
          request.evidence = &evidence;
          request.quote = row.quote;
          request.now_ms = row.quote.timestamp_ms;
          request.max_quote_age_ms = plan->max_quote_age_ms;
          request.evidence_ttl_min = plan->evidence_ttl_min;
          request.account = &account;
          request.policy = &policy;
          request.contract = &plan->contract;
          tb_shadow_service_record record;
          int erc = tb_shadow_service_evaluate(&request, &record);
          if (erc < 0) goto invalid;
          meta.quote_sequence = row.sequence;
          tb_shadow_decision_entry saved_dec;
          int drc = tb_shadow_journal_append_decision(
            &journal, &meta, &record, &saved_dec);
          if (drc == TB_SHADOW_JOURNAL_ERROR) goto invalid;
          summary->decisions++;
          if (record.decision == TB_SHADOW_ALLOWED) summary->allowed++;
          else if (record.decision == TB_SHADOW_FROZEN) summary->frozen++;
          else summary->rejected++;
          if (!summary->first_origin) summary->first_origin = origin;
          summary->last_origin = origin;
          double entry = 0;
          int direction = plan->key.side == 0 ? 1 : -1;
          if (record.allowed && record.entry > 0) {
            entry = record.entry;
          } else if (!record.allowed && record.bid > 0 &&
                     record.ask >= record.bid) {
            entry = 0.5 * (record.bid + record.ask);
          }
          if (entry > 0) {
            if (pending_count >= PENDING_MAX) goto invalid;
            uint64_t due = record.allowed ? record.deadline_ms
              : (record.origin + plan->key.horizon) * 60000ULL;
            pending[pending_count++] = (pending_outcome){
              .decision_seq = saved_dec.sequence,
              .decision_quote_seq = row.sequence,
              .due_ms = due,
              .entry = entry,
              .direction = direction,
              .allowed = record.allowed
            };
          }
        }
      }
    }
  }
  if (rc != TB_QSEQ_END || !saw_end) goto invalid;
  summary->pending_outcomes = pending_count;
  summary->journal_sequence = journal.sequence;
  memcpy(summary->journal_head, journal.head_hash, 32);
  int status = summary->completed_origin == plan->end_minute
    ? TB_SHADOW_REPLAY_OK : TB_SHADOW_REPLAY_INCOMPLETE;
  if (!tb_shadow_journal_close(&journal)) goto invalid_closed_journal;
  journal.fd = -1;
  if (fclose(stream) != 0) return TB_SHADOW_REPLAY_INVALID;
  summary->status = status;
  return status;

invalid:
  if (journal.fd >= 0) (void)tb_shadow_journal_close(&journal);
  (void)fclose(stream);
  summary->status = TB_SHADOW_REPLAY_INVALID;
  return TB_SHADOW_REPLAY_INVALID;

invalid_closed_journal:
  (void)fclose(stream);
  summary->status = TB_SHADOW_REPLAY_INVALID;
  return TB_SHADOW_REPLAY_INVALID;
}
