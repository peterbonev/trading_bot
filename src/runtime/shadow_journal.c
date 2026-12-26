#define _POSIX_C_SOURCE 200809L
#include "trading_bot/shadow_journal.h"

#include <errno.h>
#include <fcntl.h>
#include <float.h>
#include <math.h>
#include <openssl/sha.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <unistd.h>

#define HEADER_BYTES 16u
#define BODY_BYTES 512u
#define HASH_BYTES 32u
#define MAX_DECISIONS 262144u
#define MAX_FILE_BYTES UINT64_C(9223372036854775807)

_Static_assert(TB_SHADOW_JOURNAL_ABI == 1u &&
               TB_SHADOW_JOURNAL_RECORD_BYTES == 544u, "shadow journal ABI");
_Static_assert(HEADER_BYTES + TB_SHADOW_JOURNAL_RECORD_BYTES == 560u,
               "shadow journal file header");
_Static_assert(BODY_BYTES + HASH_BYTES == TB_SHADOW_JOURNAL_RECORD_BYTES,
               "shadow journal record hash layout");
_Static_assert(sizeof(double) == 8 && DBL_MANT_DIG == 53 && DBL_MAX_EXP == 1024,
               "binary64 required");

static const unsigned char HEADER_MAGIC[8] = {'T','B','S','H','J','0','0','1'};

typedef struct {
  uint32_t record_size, version, kind, flags;
  uint64_t sequence, origin, quote_ms, decision_sequence;
  uint32_t provider_id, feed_id, instrument_id, market_type_id;
  uint64_t quote_sequence;
  uint32_t decision, allowed, frozen, order_submitted, feature_abi, reason_code;
  uint32_t hypothetical_outcome_recorded, fingerprint_valid;
  uint64_t generation, deadline_ms, outcome_ms;
  double bid, ask, spread_bps, fee_bps, slip_bps, decision_latency_us;
  double proposed_qty, entry, sl, tp, outcome_price, outcome_net_bps;
  uint32_t key_instrument, key_regime, key_side, key_horizon, key_action;
  uint32_t outcome_kind, reserved32a, reserved32b;
  unsigned char data_manifest_sha256[32];
  unsigned char model_sha256[32];
  unsigned char policy_sha256[32];
  unsigned char config_sha256[32];
  unsigned char session_scope_sha256[32];
  unsigned char fingerprint[32];
  unsigned char decision_record_hash[32];
  unsigned char prev_hash[32];
  unsigned char record_hash[32];
} wire_record;

struct tb_shadow_decision_index {
  uint64_t sequence, origin, generation, quote_ms, deadline_ms, quote_sequence;
  uint32_t provider_id, feed_id, instrument_id, market_type_id;
  uint32_t key_instrument, key_regime, key_side, key_horizon, key_action;
  unsigned allowed, has_outcome;
  uint64_t outcome_ms, outcome_quote_sequence, outcome_sequence;
  double outcome_price, outcome_net_bps;
  unsigned char config_sha256[32];
  unsigned char session_scope_sha256[32];
  unsigned char data_manifest_sha256[32];
  unsigned char model_sha256[32];
  unsigned char policy_sha256[32];
  unsigned char content_hash[32];
  unsigned char record_hash[32];
  unsigned char outcome_record_hash[32];
};

static void put_u32(unsigned char *p, uint32_t v) {
  for (unsigned i = 0; i < 4; i++) p[i] = (unsigned char)(v >> (8u * i));
}

static uint32_t get_u32(const unsigned char *p) {
  uint32_t v = 0;
  for (unsigned i = 0; i < 4; i++) v |= (uint32_t)p[i] << (8u * i);
  return v;
}

static void put_u64(unsigned char *p, uint64_t v) {
  for (unsigned i = 0; i < 8; i++) p[i] = (unsigned char)(v >> (8u * i));
}

static uint64_t get_u64(const unsigned char *p) {
  uint64_t v = 0;
  for (unsigned i = 0; i < 8; i++) v |= (uint64_t)p[i] << (8u * i);
  return v;
}

static void put_f64(unsigned char *p, double value) {
  uint64_t bits = 0;
  memcpy(&bits, &value, sizeof bits);
  put_u64(p, bits);
}

static double get_f64(const unsigned char *p) {
  uint64_t bits = get_u64(p);
  double value = 0;
  memcpy(&value, &bits, sizeof value);
  return value;
}

static int hash_zero(const unsigned char hash[32]) {
  unsigned char acc = 0;
  for (unsigned i = 0; i < 32; i++) acc |= hash[i];
  return acc == 0;
}

static int hash_ok(const unsigned char hash[32]) {
  return !hash_zero(hash);
}

static int sha256_bytes(const unsigned char *data, size_t size,
                        unsigned char out[32]) {
  return SHA256(data, size, out) != NULL;
}

static int write_all(int fd, const unsigned char *data, size_t size) {
  size_t done = 0;
  while (done < size) {
    ssize_t n = write(fd, data + done, size - done);
    if (n < 0 && errno == EINTR) continue;
    if (n <= 0) return 0;
    done += (size_t)n;
  }
  return 1;
}

static int read_at(int fd, unsigned char *data, size_t size, off_t offset) {
  size_t done = 0;
  while (done < size) {
    ssize_t n = pread(fd, data + done, size - done,
                      offset + (off_t)done);
    if (n < 0 && errno == EINTR) continue;
    if (n <= 0) return 0;
    done += (size_t)n;
  }
  return 1;
}

static int sync_parent_dir(const char *path) {
  const char *slash = strrchr(path, '/');
  char directory[4096];
  if (!slash) {
    directory[0] = '.';
    directory[1] = '\0';
  } else if (slash == path) {
    directory[0] = '/';
    directory[1] = '\0';
  } else {
    size_t n = (size_t)(slash - path);
    if (n >= sizeof directory) return 0;
    memcpy(directory, path, n);
    directory[n] = '\0';
  }
  int fd = open(directory, O_RDONLY | O_CLOEXEC | O_DIRECTORY);
  if (fd < 0) return 0;
  int ok = fsync(fd) == 0;
  if (close(fd) != 0) ok = 0;
  return ok;
}

static void encode_wire(const wire_record *w,
                        unsigned char out[TB_SHADOW_JOURNAL_RECORD_BYTES]) {
  memset(out, 0, TB_SHADOW_JOURNAL_RECORD_BYTES);
  put_u32(out + 0, w->record_size);
  put_u32(out + 4, w->version);
  put_u32(out + 8, w->kind);
  put_u32(out + 12, w->flags);
  put_u64(out + 16, w->sequence);
  put_u64(out + 24, w->origin);
  put_u64(out + 32, w->quote_ms);
  put_u64(out + 40, w->decision_sequence);
  put_u32(out + 48, w->provider_id);
  put_u32(out + 52, w->feed_id);
  put_u32(out + 56, w->instrument_id);
  put_u32(out + 60, w->market_type_id);
  put_u64(out + 64, w->quote_sequence);
  put_u32(out + 72, w->decision);
  put_u32(out + 76, w->allowed);
  put_u32(out + 80, w->frozen);
  put_u32(out + 84, w->order_submitted);
  put_u32(out + 88, w->feature_abi);
  put_u32(out + 92, w->reason_code);
  put_u32(out + 96, w->hypothetical_outcome_recorded);
  put_u32(out + 100, w->fingerprint_valid);
  put_u64(out + 104, w->generation);
  put_u64(out + 112, w->deadline_ms);
  put_u64(out + 120, w->outcome_ms);
  put_f64(out + 128, w->bid);
  put_f64(out + 136, w->ask);
  put_f64(out + 144, w->spread_bps);
  put_f64(out + 152, w->fee_bps);
  put_f64(out + 160, w->slip_bps);
  put_f64(out + 168, w->decision_latency_us);
  put_f64(out + 176, w->proposed_qty);
  put_f64(out + 184, w->entry);
  put_f64(out + 192, w->sl);
  put_f64(out + 200, w->tp);
  put_f64(out + 208, w->outcome_price);
  put_f64(out + 216, w->outcome_net_bps);
  put_u32(out + 224, w->key_instrument);
  put_u32(out + 228, w->key_regime);
  put_u32(out + 232, w->key_side);
  put_u32(out + 236, w->key_horizon);
  put_u32(out + 240, w->key_action);
  put_u32(out + 244, w->outcome_kind);
  put_u32(out + 248, w->reserved32a);
  put_u32(out + 252, w->reserved32b);
  memcpy(out + 256, w->data_manifest_sha256, 32);
  memcpy(out + 288, w->model_sha256, 32);
  memcpy(out + 320, w->policy_sha256, 32);
  memcpy(out + 352, w->config_sha256, 32);
  memcpy(out + 384, w->session_scope_sha256, 32);
  memcpy(out + 416, w->fingerprint, 32);
  memcpy(out + 448, w->decision_record_hash, 32);
  memcpy(out + 480, w->prev_hash, 32);
  memcpy(out + 512, w->record_hash, 32);
}

static int decode_wire(const unsigned char in[TB_SHADOW_JOURNAL_RECORD_BYTES],
                       wire_record *w) {
  if (!in || !w) return 0;
  memset(w, 0, sizeof *w);
  w->record_size = get_u32(in + 0);
  w->version = get_u32(in + 4);
  if (w->record_size != TB_SHADOW_JOURNAL_RECORD_BYTES ||
      w->version != TB_SHADOW_JOURNAL_ABI) return 0;
  w->kind = get_u32(in + 8);
  w->flags = get_u32(in + 12);
  w->sequence = get_u64(in + 16);
  w->origin = get_u64(in + 24);
  w->quote_ms = get_u64(in + 32);
  w->decision_sequence = get_u64(in + 40);
  w->provider_id = get_u32(in + 48);
  w->feed_id = get_u32(in + 52);
  w->instrument_id = get_u32(in + 56);
  w->market_type_id = get_u32(in + 60);
  w->quote_sequence = get_u64(in + 64);
  w->decision = get_u32(in + 72);
  w->allowed = get_u32(in + 76);
  w->frozen = get_u32(in + 80);
  w->order_submitted = get_u32(in + 84);
  w->feature_abi = get_u32(in + 88);
  w->reason_code = get_u32(in + 92);
  w->hypothetical_outcome_recorded = get_u32(in + 96);
  w->fingerprint_valid = get_u32(in + 100);
  w->generation = get_u64(in + 104);
  w->deadline_ms = get_u64(in + 112);
  w->outcome_ms = get_u64(in + 120);
  w->bid = get_f64(in + 128);
  w->ask = get_f64(in + 136);
  w->spread_bps = get_f64(in + 144);
  w->fee_bps = get_f64(in + 152);
  w->slip_bps = get_f64(in + 160);
  w->decision_latency_us = get_f64(in + 168);
  w->proposed_qty = get_f64(in + 176);
  w->entry = get_f64(in + 184);
  w->sl = get_f64(in + 192);
  w->tp = get_f64(in + 200);
  w->outcome_price = get_f64(in + 208);
  w->outcome_net_bps = get_f64(in + 216);
  w->key_instrument = get_u32(in + 224);
  w->key_regime = get_u32(in + 228);
  w->key_side = get_u32(in + 232);
  w->key_horizon = get_u32(in + 236);
  w->key_action = get_u32(in + 240);
  w->outcome_kind = get_u32(in + 244);
  w->reserved32a = get_u32(in + 248);
  w->reserved32b = get_u32(in + 252);
  memcpy(w->data_manifest_sha256, in + 256, 32);
  memcpy(w->model_sha256, in + 288, 32);
  memcpy(w->policy_sha256, in + 320, 32);
  memcpy(w->config_sha256, in + 352, 32);
  memcpy(w->session_scope_sha256, in + 384, 32);
  memcpy(w->fingerprint, in + 416, 32);
  memcpy(w->decision_record_hash, in + 448, 32);
  memcpy(w->prev_hash, in + 480, 32);
  memcpy(w->record_hash, in + 512, 32);
  return 1;
}

static int window_key_ok(const wire_record *w) {
  a4n_key key = {
    .instrument = w->key_instrument,
    .regime = w->key_regime,
    .side = w->key_side,
    .horizon = w->key_horizon,
    .action = w->key_action
  };
  return a4n_key_ok(key);
}

static int decision_provenance_ok(const wire_record *w) {
  return hash_ok(w->data_manifest_sha256) && hash_ok(w->model_sha256) &&
         hash_ok(w->policy_sha256) && hash_ok(w->config_sha256) &&
         hash_ok(w->session_scope_sha256);
}

static int validate_decision_wire(const wire_record *w) {
  if (!w || w->record_size != TB_SHADOW_JOURNAL_RECORD_BYTES ||
      w->version != TB_SHADOW_JOURNAL_ABI ||
      w->kind != TB_SHADOW_RECORD_DECISION) return 0;
  if ((w->flags & TB_SHADOW_FLAG_SHADOW_ONLY) == 0 ||
      (w->flags & TB_SHADOW_FLAG_HYPOTHETICAL_OUTCOME) != 0 ||
      (w->flags & ~(TB_SHADOW_FLAG_SHADOW_ONLY |
                    TB_SHADOW_FLAG_MODEL_QUALIFIED |
                    TB_SHADOW_FLAG_AUTHENTIC_DATA)) != 0) return 0;
  if (w->order_submitted != 0 || w->hypothetical_outcome_recorded != 0 ||
      w->feature_abi != 1u || w->decision_sequence != 0 ||
      w->outcome_ms != 0 || w->outcome_price != 0 ||
      w->outcome_net_bps != 0 || w->outcome_kind != 0 ||
      !hash_zero(w->decision_record_hash)) return 0;
  if (w->reserved32a != 0 || w->reserved32b != 0 ||
      !decision_provenance_ok(w)) return 0;
  if (w->decision > TB_SHADOW_FROZEN ||
      w->reason_code != w->decision ||
      w->allowed != (w->decision == TB_SHADOW_ALLOWED ? 1u : 0u) ||
      w->frozen != (w->decision == TB_SHADOW_FROZEN ? 1u : 0u)) return 0;
  if (!w->sequence || !w->origin || !w->generation || !w->quote_ms ||
      !w->quote_sequence || w->quote_ms / 60000ULL > w->origin ||
      !window_key_ok(w)) return 0;
  if (!isfinite(w->bid) || w->bid < 0 ||
      !isfinite(w->ask) || w->ask < 0 ||
      !isfinite(w->spread_bps) || w->spread_bps < 0 ||
      !isfinite(w->fee_bps) || w->fee_bps < 0 ||
      !isfinite(w->slip_bps) || w->slip_bps < 0 ||
      !isfinite(w->decision_latency_us) || w->decision_latency_us < 0) return 0;
  if (w->fingerprint_valid > 1 ||
      (w->fingerprint_valid && !hash_ok(w->fingerprint)) ||
      (!w->fingerprint_valid && !hash_zero(w->fingerprint))) return 0;
  if (w->decision == TB_SHADOW_ALLOWED) {
    a4n_key key = {
      .instrument = w->key_instrument, .regime = w->key_regime,
      .side = w->key_side, .horizon = w->key_horizon,
      .action = w->key_action
    };
    if (w->fingerprint_valid != 1u) return 0;
    if (!(isfinite(w->proposed_qty) && w->proposed_qty > 0 &&
          isfinite(w->entry) && w->entry > 0 &&
          isfinite(w->sl) && w->sl > 0 &&
          isfinite(w->tp) && w->tp > 0)) return 0;
    if (key.side == 0) {
      if (!(w->sl < w->entry && w->entry < w->tp)) return 0;
    } else {
      if (!(w->tp < w->entry && w->entry < w->sl)) return 0;
    }
    if (w->bid <= 0 || w->ask <= 0 || w->ask < w->bid) return 0;
    if (w->origin > UINT64_MAX / 60000ULL - 60ULL) return 0;
    uint64_t deadline = (w->origin + key.horizon) * 60000ULL;
    if (w->deadline_ms != deadline) return 0;
  } else {
    if (w->proposed_qty != 0 || w->entry != 0 || w->sl != 0 ||
        w->tp != 0 || w->deadline_ms != 0) return 0;
  }
  return 1;
}

static void index_from_wire(const wire_record *w,
                            const unsigned char content_hash[32],
                            struct tb_shadow_decision_index *d) {
  memset(d, 0, sizeof *d);
  d->sequence = w->sequence;
  d->origin = w->origin;
  d->generation = w->generation;
  d->quote_ms = w->quote_ms;
  d->deadline_ms = w->deadline_ms;
  d->quote_sequence = w->quote_sequence;
  d->provider_id = w->provider_id;
  d->feed_id = w->feed_id;
  d->instrument_id = w->instrument_id;
  d->market_type_id = w->market_type_id;
  d->key_instrument = w->key_instrument;
  d->key_regime = w->key_regime;
  d->key_side = w->key_side;
  d->key_horizon = w->key_horizon;
  d->key_action = w->key_action;
  d->allowed = w->allowed;
  memcpy(d->config_sha256, w->config_sha256, 32);
  memcpy(d->session_scope_sha256, w->session_scope_sha256, 32);
  memcpy(d->data_manifest_sha256, w->data_manifest_sha256, 32);
  memcpy(d->model_sha256, w->model_sha256, 32);
  memcpy(d->policy_sha256, w->policy_sha256, 32);
  memcpy(d->content_hash, content_hash, 32);
  memcpy(d->record_hash, w->record_hash, 32);
}

static int same_decision_identity(const struct tb_shadow_decision_index *d,
                                  const wire_record *w) {
  return d->provider_id == w->provider_id &&
         d->feed_id == w->feed_id &&
         d->instrument_id == w->instrument_id &&
         d->market_type_id == w->market_type_id &&
         d->origin == w->origin &&
         d->generation == w->generation &&
         d->key_instrument == w->key_instrument &&
         d->key_regime == w->key_regime &&
         d->key_side == w->key_side &&
         d->key_horizon == w->key_horizon &&
         d->key_action == w->key_action &&
         memcmp(d->config_sha256, w->config_sha256, 32) == 0 &&
         memcmp(d->session_scope_sha256, w->session_scope_sha256, 32) == 0;
}

static int decision_content_hash(const unsigned char record[TB_SHADOW_JOURNAL_RECORD_BYTES],
                                 unsigned char out[32]) {
  unsigned char copy[BODY_BYTES];
  memcpy(copy, record, BODY_BYTES);
  memset(copy + 16, 0, 8);   /* sequence is chain position, not content */
  memset(copy + 480, 0, 32); /* previous hash is chain position */
  memset(copy + 168, 0, 8);  /* measured latency is not decision identity */
  return sha256_bytes(copy, BODY_BYTES, out);
}

static int index_reserve(tb_shadow_journal *j, size_t need) {
  if (need <= j->index_cap) return 1;
  if (need > MAX_DECISIONS) return 0;
  size_t cap = j->index_cap ? j->index_cap : 64u;
  while (cap < need) {
    if (cap > MAX_DECISIONS / 2u) {
      cap = MAX_DECISIONS;
      break;
    }
    cap *= 2u;
  }
  struct tb_shadow_decision_index *next =
    realloc(j->index, cap * sizeof *next);
  if (!next) return 0;
  j->index = next;
  j->index_cap = cap;
  return 1;
}

static size_t index_first_origin(const tb_shadow_journal *j, uint64_t origin) {
  size_t lo = 0, hi = j->index_count;
  while (lo < hi) {
    size_t mid = lo + (hi - lo) / 2u;
    if (j->index[mid].origin < origin) lo = mid + 1u;
    else hi = mid;
  }
  return lo;
}

static struct tb_shadow_decision_index *index_find_sequence(
    tb_shadow_journal *j, uint64_t sequence) {
  size_t lo = 0, hi = j->index_count;
  while (lo < hi) {
    size_t mid = lo + (hi - lo) / 2u;
    if (j->index[mid].sequence < sequence) lo = mid + 1u;
    else hi = mid;
  }
  if (lo < j->index_count && j->index[lo].sequence == sequence)
    return &j->index[lo];
  return NULL;
}

static int validate_outcome_wire(const wire_record *w,
                                 const struct tb_shadow_decision_index *d) {
  if (!w || !d || w->record_size != TB_SHADOW_JOURNAL_RECORD_BYTES ||
      w->version != TB_SHADOW_JOURNAL_ABI ||
      w->kind != TB_SHADOW_RECORD_HYPOTHETICAL_OUTCOME) return 0;
  if (w->flags != (TB_SHADOW_FLAG_SHADOW_ONLY |
                   TB_SHADOW_FLAG_HYPOTHETICAL_OUTCOME)) return 0;
  if (w->order_submitted != 0 || w->hypothetical_outcome_recorded != 1u ||
      w->outcome_kind != TB_SHADOW_OUTCOME_HYPOTHETICAL ||
      w->decision != 0 || w->allowed != 0 || w->frozen != 0 ||
      w->feature_abi != 0 || w->reason_code != 0 ||
      w->fingerprint_valid != 0 || w->deadline_ms != 0 ||
      w->bid != 0 || w->ask != 0 || w->spread_bps != 0 ||
      w->fee_bps != 0 || w->slip_bps != 0 || w->decision_latency_us != 0 ||
      w->proposed_qty != 0 || w->entry != 0 || w->sl != 0 || w->tp != 0 ||
      !hash_zero(w->fingerprint)) return 0;
  if (w->reserved32a != 0 || w->reserved32b != 0 ||
      !decision_provenance_ok(w)) return 0;
  if (!w->sequence || !w->decision_sequence ||
      w->decision_sequence != d->sequence || w->sequence <= d->sequence ||
      !w->outcome_ms || w->outcome_ms <= d->quote_ms ||
      w->origin != w->outcome_ms / 60000ULL ||
      w->quote_ms != w->outcome_ms ||
      w->origin < d->origin ||
      !w->quote_sequence ||
      w->quote_sequence <= d->quote_sequence) return 0;
  if (d->allowed && w->outcome_ms < d->deadline_ms) return 0;
  if (!isfinite(w->outcome_price) || w->outcome_price <= 0 ||
      !isfinite(w->outcome_net_bps)) return 0;
  if (w->generation != d->generation ||
      w->provider_id != d->provider_id || w->feed_id != d->feed_id ||
      w->instrument_id != d->instrument_id ||
      w->market_type_id != d->market_type_id ||
      w->key_instrument != d->key_instrument ||
      w->key_regime != d->key_regime || w->key_side != d->key_side ||
      w->key_horizon != d->key_horizon || w->key_action != d->key_action ||
      memcmp(w->config_sha256, d->config_sha256, 32) != 0 ||
      memcmp(w->session_scope_sha256, d->session_scope_sha256, 32) != 0 ||
      memcmp(w->data_manifest_sha256, d->data_manifest_sha256, 32) != 0 ||
      memcmp(w->model_sha256, d->model_sha256, 32) != 0 ||
      memcmp(w->policy_sha256, d->policy_sha256, 32) != 0 ||
      memcmp(w->decision_record_hash, d->record_hash, 32) != 0) return 0;
  return 1;
}

static void fill_decision_entry(const wire_record *w,
                                tb_shadow_decision_entry *out) {
  out->sequence = w->sequence;
  out->origin = w->origin;
  out->quote_ms = w->quote_ms;
  out->deadline_ms = w->deadline_ms;
  memcpy(out->record_hash, w->record_hash, 32);
  memcpy(out->prev_hash, w->prev_hash, 32);
  memset(&out->record, 0, sizeof out->record);
  out->record.schema = 1u;
  out->record.mode = TB_SHADOW_ONLY;
  out->record.decision = w->decision;
  out->record.allowed = w->allowed;
  out->record.frozen = w->frozen;
  out->record.order_submitted = 0u;
  out->record.feature_abi = w->feature_abi;
  out->record.reason_code = w->reason_code;
  out->record.hypothetical_outcome_recorded = w->hypothetical_outcome_recorded;
  out->record.origin = w->origin;
  out->record.generation = w->generation;
  out->record.quote_ms = w->quote_ms;
  out->record.key = (a4n_key){
    .instrument = w->key_instrument, .regime = w->key_regime,
    .side = w->key_side, .horizon = w->key_horizon,
    .action = w->key_action
  };
  out->record.bid = w->bid;
  out->record.ask = w->ask;
  out->record.spread_bps = w->spread_bps;
  out->record.fee_bps = w->fee_bps;
  out->record.slip_bps = w->slip_bps;
  out->record.decision_latency_us = w->decision_latency_us;
  out->record.proposed_qty = w->proposed_qty;
  out->record.entry = w->entry;
  out->record.sl = w->sl;
  out->record.tp = w->tp;
  out->record.deadline_ms = w->deadline_ms;
  memcpy(out->record.fingerprint, w->fingerprint, 32);
  out->record.fingerprint_valid = w->fingerprint_valid;
  memset(&out->meta, 0, sizeof out->meta);
  out->meta.provider_id = w->provider_id;
  out->meta.feed_id = w->feed_id;
  out->meta.instrument_id = w->instrument_id;
  out->meta.market_type_id = w->market_type_id;
  out->meta.quote_sequence = w->quote_sequence;
  memcpy(out->meta.data_manifest_sha256, w->data_manifest_sha256, 32);
  memcpy(out->meta.model_sha256, w->model_sha256, 32);
  memcpy(out->meta.policy_sha256, w->policy_sha256, 32);
  memcpy(out->meta.config_sha256, w->config_sha256, 32);
  memcpy(out->meta.session_scope_sha256, w->session_scope_sha256, 32);
  out->meta.model_qualified =
    (w->flags & TB_SHADOW_FLAG_MODEL_QUALIFIED) ? 1u : 0u;
  out->meta.authentic_market_data =
    (w->flags & TB_SHADOW_FLAG_AUTHENTIC_DATA) ? 1u : 0u;
}

static void fill_outcome_entry(const wire_record *w,
                               tb_shadow_outcome_entry *out) {
  out->sequence = w->sequence;
  out->decision_sequence = w->decision_sequence;
  out->outcome_ms = w->outcome_ms;
  out->outcome_quote_sequence = w->quote_sequence;
  out->outcome_price = w->outcome_price;
  out->outcome_net_bps = w->outcome_net_bps;
  out->outcome_kind = w->outcome_kind;
  memcpy(out->record_hash, w->record_hash, 32);
  memcpy(out->decision_record_hash, w->decision_record_hash, 32);
}

static int scan_fd(int fd, off_t size, tb_shadow_journal *j) {
  if (!j || fd < 0 || size < (off_t)HEADER_BYTES) return 0;
  uint64_t bytes = (uint64_t)size;
  if (bytes > MAX_FILE_BYTES ||
      (bytes - HEADER_BYTES) % TB_SHADOW_JOURNAL_RECORD_BYTES != 0) return 0;
  unsigned char header[HEADER_BYTES];
  if (!read_at(fd, header, HEADER_BYTES, 0)) return 0;
  if (memcmp(header, HEADER_MAGIC, 8) != 0 ||
      get_u32(header + 8) != TB_SHADOW_JOURNAL_ABI ||
      get_u32(header + 12) != TB_SHADOW_JOURNAL_RECORD_BYTES) return 0;
  uint64_t count = (bytes - HEADER_BYTES) / TB_SHADOW_JOURNAL_RECORD_BYTES;
  memset(j->head_hash, 0, 32);
  j->sequence = 0;
  j->decisions = j->allowed = j->rejected = j->frozen = j->outcomes = 0;
  j->model_qualified_any = j->authentic_market_data_any = 0;
  for (uint64_t i = 0; i < count; i++) {
    uint64_t offset = HEADER_BYTES + i * TB_SHADOW_JOURNAL_RECORD_BYTES;
    if (offset > MAX_FILE_BYTES ||
        offset + TB_SHADOW_JOURNAL_RECORD_BYTES > bytes) return 0;
    unsigned char raw[TB_SHADOW_JOURNAL_RECORD_BYTES];
    if (!read_at(fd, raw, sizeof raw, (off_t)offset)) return 0;
    unsigned char digest[32];
    if (!sha256_bytes(raw, BODY_BYTES, digest) ||
        memcmp(digest, raw + BODY_BYTES, HASH_BYTES) != 0) return 0;
    wire_record w;
    if (!decode_wire(raw, &w) || w.sequence != i + 1u ||
        memcmp(w.prev_hash, j->head_hash, 32) != 0) return 0;
    if (w.kind == TB_SHADOW_RECORD_DECISION) {
      if (!validate_decision_wire(&w)) return 0;
      unsigned char content[32];
      if (!decision_content_hash(raw, content)) return 0;
      if (j->index_count &&
          w.origin < j->index[j->index_count - 1u].origin) return 0;
      size_t pos = index_first_origin(j, w.origin);
      for (size_t k = pos;
           k < j->index_count && j->index[k].origin == w.origin; k++) {
        if (same_decision_identity(&j->index[k], &w)) return 0;
      }
      if (!index_reserve(j, j->index_count + 1u)) return 0;
      index_from_wire(&w, content, &j->index[j->index_count++]);
      j->decisions++;
      if (w.decision == TB_SHADOW_ALLOWED) j->allowed++;
      else if (w.decision == TB_SHADOW_FROZEN) j->frozen++;
      else j->rejected++;
      if (w.flags & TB_SHADOW_FLAG_MODEL_QUALIFIED) j->model_qualified_any = 1;
      if (w.flags & TB_SHADOW_FLAG_AUTHENTIC_DATA) j->authentic_market_data_any = 1;
    } else if (w.kind == TB_SHADOW_RECORD_HYPOTHETICAL_OUTCOME) {
      struct tb_shadow_decision_index *d =
        index_find_sequence(j, w.decision_sequence);
      if (!d || d->has_outcome || !validate_outcome_wire(&w, d)) return 0;
      d->has_outcome = 1u;
      d->outcome_sequence = w.sequence;
      d->outcome_ms = w.outcome_ms;
      d->outcome_quote_sequence = w.quote_sequence;
      d->outcome_price = w.outcome_price;
      d->outcome_net_bps = w.outcome_net_bps;
      memcpy(d->outcome_record_hash, w.record_hash, 32);
      j->outcomes++;
    } else {
      return 0;
    }
    memcpy(j->head_hash, w.record_hash, 32);
    j->sequence = w.sequence;
  }
  return j->sequence == count;
}

static int append_raw(tb_shadow_journal *j,
                      const unsigned char raw[TB_SHADOW_JOURNAL_RECORD_BYTES]) {
  struct stat st;
  if (fstat(j->fd, &st) != 0 || !S_ISREG(st.st_mode) || st.st_size < 0) {
    j->blocked = 1;
    return 0;
  }
  uint64_t current = (uint64_t)st.st_size;
  uint64_t expected = HEADER_BYTES + j->sequence * TB_SHADOW_JOURNAL_RECORD_BYTES;
  if (current != expected ||
      current > MAX_FILE_BYTES - TB_SHADOW_JOURNAL_RECORD_BYTES) {
    j->blocked = 1;
    return 0;
  }
  if (!write_all(j->fd, raw, TB_SHADOW_JOURNAL_RECORD_BYTES)) {
    j->blocked = 1;
    if (ftruncate(j->fd, (off_t)current) == 0) {
      (void)fsync(j->fd);
    }
    return 0;
  }
  if (fsync(j->fd) != 0) {
    j->blocked = 1;
    return 0;
  }
  return 1;
}

int tb_shadow_journal_open(const char *path, tb_shadow_journal *out) {
  if (!path || !*path || !out) return 0;
  memset(out, 0, sizeof *out);
  out->fd = -1;
  out->blocked = 1;
  int created = 0;
  int fd = open(path, O_RDWR | O_APPEND | O_CLOEXEC | O_NOFOLLOW);
  if (fd < 0 && errno == ENOENT) {
    fd = open(path, O_RDWR | O_APPEND | O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW,
              0600);
    if (fd >= 0) created = 1;
  }
  if (fd < 0) return 0;
  if (flock(fd, LOCK_EX | LOCK_NB) != 0) {
    (void)close(fd);
    return 0;
  }
  struct stat st;
  if (fstat(fd, &st) != 0 || !S_ISREG(st.st_mode) || st.st_size < 0) {
    (void)close(fd);
    return 0;
  }
  out->fd = fd;
  if (created) {
    unsigned char header[HEADER_BYTES];
    memcpy(header, HEADER_MAGIC, 8);
    put_u32(header + 8, TB_SHADOW_JOURNAL_ABI);
    put_u32(header + 12, TB_SHADOW_JOURNAL_RECORD_BYTES);
    if (!write_all(fd, header, sizeof header) || fsync(fd) != 0 ||
        !sync_parent_dir(path)) {
      (void)close(fd);
      memset(out, 0, sizeof *out);
      out->fd = -1;
      out->blocked = 1;
      return 0;
    }
    out->blocked = 0;
    return 1;
  }
  out->blocked = 0;
  if (!scan_fd(fd, st.st_size, out)) {
    free(out->index);
    memset(out, 0, sizeof *out);
    out->fd = -1;
    out->blocked = 1;
    (void)close(fd);
    return 0;
  }
  return 1;
}

int tb_shadow_journal_append_decision(tb_shadow_journal *j,
                                      const tb_shadow_decision_meta *meta,
                                      const tb_shadow_service_record *record,
                                      tb_shadow_decision_entry *saved) {
  if (!j || j->fd < 0 || j->blocked || !meta || !record) return TB_SHADOW_JOURNAL_ERROR;
  if (record->schema != 1u || record->mode != TB_SHADOW_ONLY ||
      record->order_submitted != 0u ||
      record->hypothetical_outcome_recorded != 0u)
    return TB_SHADOW_JOURNAL_ERROR;
  if (meta->model_qualified > 1u || meta->authentic_market_data > 1u ||
      !meta->quote_sequence ||
      !hash_ok(meta->data_manifest_sha256) ||
      !hash_ok(meta->model_sha256) || !hash_ok(meta->policy_sha256) ||
      !hash_ok(meta->config_sha256) ||
      !hash_ok(meta->session_scope_sha256)) return TB_SHADOW_JOURNAL_ERROR;
  if (j->sequence == UINT64_MAX ||
      j->sequence >= (MAX_FILE_BYTES - HEADER_BYTES) / TB_SHADOW_JOURNAL_RECORD_BYTES)
    return TB_SHADOW_JOURNAL_ERROR;
  wire_record w;
  memset(&w, 0, sizeof w);
  w.record_size = TB_SHADOW_JOURNAL_RECORD_BYTES;
  w.version = TB_SHADOW_JOURNAL_ABI;
  w.kind = TB_SHADOW_RECORD_DECISION;
  w.flags = TB_SHADOW_FLAG_SHADOW_ONLY |
            (meta->model_qualified ? TB_SHADOW_FLAG_MODEL_QUALIFIED : 0u) |
            (meta->authentic_market_data ? TB_SHADOW_FLAG_AUTHENTIC_DATA : 0u);
  w.sequence = j->sequence + 1u;
  w.origin = record->origin;
  w.quote_ms = record->quote_ms;
  w.provider_id = meta->provider_id;
  w.feed_id = meta->feed_id;
  w.instrument_id = meta->instrument_id;
  w.market_type_id = meta->market_type_id;
  w.quote_sequence = meta->quote_sequence;
  w.decision = record->decision;
  w.allowed = record->allowed;
  w.frozen = record->frozen;
  w.order_submitted = record->order_submitted;
  w.feature_abi = record->feature_abi;
  w.reason_code = record->reason_code;
  w.hypothetical_outcome_recorded = record->hypothetical_outcome_recorded;
  w.fingerprint_valid = record->fingerprint_valid;
  w.generation = record->generation;
  w.deadline_ms = record->deadline_ms;
  w.bid = record->bid;
  w.ask = record->ask;
  w.spread_bps = record->spread_bps;
  w.fee_bps = record->fee_bps;
  w.slip_bps = record->slip_bps;
  w.decision_latency_us = record->decision_latency_us;
  w.proposed_qty = record->proposed_qty;
  w.entry = record->entry;
  w.sl = record->sl;
  w.tp = record->tp;
  w.key_instrument = record->key.instrument;
  w.key_regime = record->key.regime;
  w.key_side = record->key.side;
  w.key_horizon = record->key.horizon;
  w.key_action = record->key.action;
  memcpy(w.data_manifest_sha256, meta->data_manifest_sha256, 32);
  memcpy(w.model_sha256, meta->model_sha256, 32);
  memcpy(w.policy_sha256, meta->policy_sha256, 32);
  memcpy(w.config_sha256, meta->config_sha256, 32);
  memcpy(w.session_scope_sha256, meta->session_scope_sha256, 32);
  memcpy(w.fingerprint, record->fingerprint, 32);
  memcpy(w.prev_hash, j->head_hash, 32);
  if (!validate_decision_wire(&w)) return TB_SHADOW_JOURNAL_ERROR;
  unsigned char raw[TB_SHADOW_JOURNAL_RECORD_BYTES];
  encode_wire(&w, raw);
  unsigned char digest[32];
  if (!sha256_bytes(raw, BODY_BYTES, digest)) return TB_SHADOW_JOURNAL_ERROR;
  memcpy(w.record_hash, digest, 32);
  memcpy(raw + BODY_BYTES, digest, 32);
  unsigned char content[32];
  if (!decision_content_hash(raw, content)) return TB_SHADOW_JOURNAL_ERROR;
  size_t pos = index_first_origin(j, w.origin);
  for (size_t k = pos;
       k < j->index_count && j->index[k].origin == w.origin; k++) {
    if (!same_decision_identity(&j->index[k], &w)) continue;
    if (memcmp(j->index[k].content_hash, content, 32) != 0)
      return TB_SHADOW_JOURNAL_ERROR;
    if (saved) {
      if (j->index[k].sequence == 0 ||
          j->index[k].sequence >
            (MAX_FILE_BYTES - HEADER_BYTES) / TB_SHADOW_JOURNAL_RECORD_BYTES)
        return TB_SHADOW_JOURNAL_ERROR;
      uint64_t old_off = HEADER_BYTES +
        (j->index[k].sequence - 1u) * TB_SHADOW_JOURNAL_RECORD_BYTES;
      unsigned char old_raw[TB_SHADOW_JOURNAL_RECORD_BYTES];
      if (!read_at(j->fd, old_raw, sizeof old_raw, (off_t)old_off) ||
          !sha256_bytes(old_raw, BODY_BYTES, digest) ||
          memcmp(digest, old_raw + BODY_BYTES, HASH_BYTES) != 0)
        return TB_SHADOW_JOURNAL_ERROR;
      wire_record old;
      if (!decode_wire(old_raw, &old) || !validate_decision_wire(&old))
        return TB_SHADOW_JOURNAL_ERROR;
      fill_decision_entry(&old, saved);
    }
    return TB_SHADOW_JOURNAL_DUPLICATE;
  }
  if (j->index_count && w.origin < j->index[j->index_count - 1u].origin)
    return TB_SHADOW_JOURNAL_ERROR;
  if (!index_reserve(j, j->index_count + 1u)) return TB_SHADOW_JOURNAL_ERROR;
  if (!append_raw(j, raw)) return TB_SHADOW_JOURNAL_ERROR;
  index_from_wire(&w, content, &j->index[j->index_count++]);
  j->sequence = w.sequence;
  memcpy(j->head_hash, w.record_hash, 32);
  j->decisions++;
  if (w.decision == TB_SHADOW_ALLOWED) j->allowed++;
  else if (w.decision == TB_SHADOW_FROZEN) j->frozen++;
  else j->rejected++;
  if (w.flags & TB_SHADOW_FLAG_MODEL_QUALIFIED) j->model_qualified_any = 1;
  if (w.flags & TB_SHADOW_FLAG_AUTHENTIC_DATA) j->authentic_market_data_any = 1;
  if (saved) fill_decision_entry(&w, saved);
  return TB_SHADOW_JOURNAL_OK;
}

int tb_shadow_journal_append_outcome(tb_shadow_journal *j,
                                     uint64_t decision_sequence,
                                     uint64_t outcome_ms,
                                     uint64_t outcome_quote_sequence,
                                     double outcome_price,
                                     double outcome_net_bps,
                                     tb_shadow_outcome_entry *saved) {
  if (!j || j->fd < 0 || j->blocked || !decision_sequence ||
      !outcome_ms || !outcome_quote_sequence ||
      !isfinite(outcome_price) || outcome_price <= 0 ||
      !isfinite(outcome_net_bps)) return TB_SHADOW_JOURNAL_ERROR;
  struct tb_shadow_decision_index *d =
    index_find_sequence(j, decision_sequence);
  if (!d) return TB_SHADOW_JOURNAL_ERROR;
  if (outcome_ms <= d->quote_ms ||
      outcome_quote_sequence <= d->quote_sequence ||
      outcome_ms / 60000ULL < d->origin ||
      (d->allowed && outcome_ms < d->deadline_ms))
    return TB_SHADOW_JOURNAL_ERROR;
  if (d->has_outcome) {
    if (d->outcome_ms != outcome_ms ||
        d->outcome_quote_sequence != outcome_quote_sequence ||
        d->outcome_price != outcome_price ||
        d->outcome_net_bps != outcome_net_bps)
      return TB_SHADOW_JOURNAL_ERROR;
    if (saved) {
      saved->sequence = d->outcome_sequence;
      saved->decision_sequence = d->sequence;
      saved->outcome_ms = d->outcome_ms;
      saved->outcome_quote_sequence = d->outcome_quote_sequence;
      saved->outcome_price = d->outcome_price;
      saved->outcome_net_bps = d->outcome_net_bps;
      saved->outcome_kind = TB_SHADOW_OUTCOME_HYPOTHETICAL;
      memcpy(saved->record_hash, d->outcome_record_hash, 32);
      memcpy(saved->decision_record_hash, d->record_hash, 32);
    }
    return TB_SHADOW_JOURNAL_DUPLICATE;
  }
  if (j->sequence == UINT64_MAX ||
      j->sequence >= (MAX_FILE_BYTES - HEADER_BYTES) / TB_SHADOW_JOURNAL_RECORD_BYTES)
    return TB_SHADOW_JOURNAL_ERROR;
  wire_record w;
  memset(&w, 0, sizeof w);
  w.record_size = TB_SHADOW_JOURNAL_RECORD_BYTES;
  w.version = TB_SHADOW_JOURNAL_ABI;
  w.kind = TB_SHADOW_RECORD_HYPOTHETICAL_OUTCOME;
  w.flags = TB_SHADOW_FLAG_SHADOW_ONLY | TB_SHADOW_FLAG_HYPOTHETICAL_OUTCOME;
  w.sequence = j->sequence + 1u;
  w.origin = outcome_ms / 60000ULL;
  w.quote_ms = outcome_ms;
  w.decision_sequence = d->sequence;
  w.provider_id = d->provider_id;
  w.feed_id = d->feed_id;
  w.instrument_id = d->instrument_id;
  w.market_type_id = d->market_type_id;
  w.quote_sequence = outcome_quote_sequence;
  w.hypothetical_outcome_recorded = 1u;
  w.generation = d->generation;
  w.outcome_ms = outcome_ms;
  w.outcome_price = outcome_price;
  w.outcome_net_bps = outcome_net_bps;
  w.key_instrument = d->key_instrument;
  w.key_regime = d->key_regime;
  w.key_side = d->key_side;
  w.key_horizon = d->key_horizon;
  w.key_action = d->key_action;
  w.outcome_kind = TB_SHADOW_OUTCOME_HYPOTHETICAL;
  memcpy(w.data_manifest_sha256, d->data_manifest_sha256, 32);
  memcpy(w.model_sha256, d->model_sha256, 32);
  memcpy(w.policy_sha256, d->policy_sha256, 32);
  memcpy(w.config_sha256, d->config_sha256, 32);
  memcpy(w.session_scope_sha256, d->session_scope_sha256, 32);
  memcpy(w.decision_record_hash, d->record_hash, 32);
  memcpy(w.prev_hash, j->head_hash, 32);
  if (!validate_outcome_wire(&w, d)) return TB_SHADOW_JOURNAL_ERROR;
  unsigned char raw[TB_SHADOW_JOURNAL_RECORD_BYTES];
  encode_wire(&w, raw);
  unsigned char digest[32];
  if (!sha256_bytes(raw, BODY_BYTES, digest)) return TB_SHADOW_JOURNAL_ERROR;
  memcpy(w.record_hash, digest, 32);
  memcpy(raw + BODY_BYTES, digest, 32);
  if (!append_raw(j, raw)) return TB_SHADOW_JOURNAL_ERROR;
  d->has_outcome = 1u;
  d->outcome_sequence = w.sequence;
  d->outcome_ms = outcome_ms;
  d->outcome_quote_sequence = outcome_quote_sequence;
  d->outcome_price = outcome_price;
  d->outcome_net_bps = outcome_net_bps;
  memcpy(d->outcome_record_hash, w.record_hash, 32);
  j->sequence = w.sequence;
  memcpy(j->head_hash, w.record_hash, 32);
  j->outcomes++;
  if (saved) fill_outcome_entry(&w, saved);
  return TB_SHADOW_JOURNAL_OK;
}

int tb_shadow_journal_close(tb_shadow_journal *j) {
  if (!j) return 0;
  int ok = 1;
  if (j->fd >= 0) {
    if (close(j->fd) != 0) ok = 0;
    j->fd = -1;
  }
  free(j->index);
  j->index = NULL;
  j->index_count = 0;
  j->index_cap = 0;
  j->blocked = 1;
  return ok;
}

int tb_shadow_journal_verify(const char *path,
                             tb_shadow_journal_summary *summary) {
  if (summary) memset(summary, 0, sizeof *summary);
  if (!path || !*path) return 0;
  int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
  if (fd < 0) return 0;
  struct stat st;
  if (fstat(fd, &st) != 0 || !S_ISREG(st.st_mode) || st.st_size < 0) {
    (void)close(fd);
    return 0;
  }
  tb_shadow_journal j;
  memset(&j, 0, sizeof j);
  j.fd = fd;
  int ok = scan_fd(fd, st.st_size, &j);
  if (ok && summary) {
    summary->records = j.sequence;
    summary->decisions = j.decisions;
    summary->allowed = j.allowed;
    summary->rejected = j.rejected;
    summary->frozen = j.frozen;
    summary->outcomes = j.outcomes;
    summary->last_sequence = j.sequence;
    memcpy(summary->head_hash, j.head_hash, 32);
    summary->model_qualified_any = j.model_qualified_any;
    summary->authentic_market_data_any = j.authentic_market_data_any;
    summary->order_submitted_any = 0;
  }
  free(j.index);
  (void)close(fd);
  return ok;
}
