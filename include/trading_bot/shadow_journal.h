#ifndef TB_SHADOW_JOURNAL_H
#define TB_SHADOW_JOURNAL_H

#include "trading_bot/shadow_service.h"
#include <stddef.h>
#include <stdint.h>

/* Native read-only shadow decision journal. The journal records evidence and
 * hypothetical outcomes only; it has no broker or order-submission authority. */
#define TB_SHADOW_JOURNAL_ABI 1u
#define TB_SHADOW_JOURNAL_RECORD_BYTES 544u

enum {
  TB_SHADOW_JOURNAL_ERROR = -1,
  TB_SHADOW_JOURNAL_DUPLICATE = 0,
  TB_SHADOW_JOURNAL_OK = 1
};

enum {
  TB_SHADOW_RECORD_DECISION = 1u,
  TB_SHADOW_RECORD_HYPOTHETICAL_OUTCOME = 2u
};

enum {
  TB_SHADOW_OUTCOME_HYPOTHETICAL = 1u
};

#define TB_SHADOW_FLAG_SHADOW_ONLY           (1u << 0)
#define TB_SHADOW_FLAG_HYPOTHETICAL_OUTCOME  (1u << 1)
#define TB_SHADOW_FLAG_MODEL_QUALIFIED       (1u << 2)
#define TB_SHADOW_FLAG_AUTHENTIC_DATA        (1u << 3)

typedef struct {
  uint32_t provider_id, feed_id, instrument_id, market_type_id;
  uint64_t quote_sequence;
  unsigned char data_manifest_sha256[32];
  unsigned char model_sha256[32];
  unsigned char policy_sha256[32];
  unsigned char config_sha256[32];
  unsigned char session_scope_sha256[32];
  unsigned model_qualified;     /* never grants order authority */
  unsigned authentic_market_data;
} tb_shadow_decision_meta;

typedef struct {
  uint64_t sequence, origin, quote_ms, deadline_ms;
  unsigned char record_hash[32], prev_hash[32];
  tb_shadow_service_record record;
  tb_shadow_decision_meta meta;
} tb_shadow_decision_entry;

typedef struct {
  uint64_t sequence, decision_sequence, outcome_ms, outcome_quote_sequence;
  double outcome_price, outcome_net_bps;
  unsigned outcome_kind;
  unsigned char record_hash[32], decision_record_hash[32];
} tb_shadow_outcome_entry;

typedef struct {
  uint64_t records, decisions, allowed, rejected, frozen, outcomes;
  uint64_t last_sequence;
  unsigned char head_hash[32];
  unsigned model_qualified_any, authentic_market_data_any;
  unsigned order_submitted_any;
} tb_shadow_journal_summary;

struct tb_shadow_decision_index;

typedef struct {
  int fd;
  int blocked;
  uint64_t sequence, decisions, allowed, rejected, frozen, outcomes;
  unsigned model_qualified_any, authentic_market_data_any;
  unsigned char head_hash[32];
  struct tb_shadow_decision_index *index;
  size_t index_count, index_cap;
} tb_shadow_journal;

/* Opens an existing valid journal or creates a new one without truncation.
 * Holds a non-blocking exclusive lock until close. Returns 1 on success. */
int tb_shadow_journal_open(const char *path, tb_shadow_journal *out);

/* Appends one immutable decision record. Exact replay of the same identity and
 * content returns TB_SHADOW_JOURNAL_DUPLICATE without writing. A conflicting
 * decision with the same identity, malformed input or I/O failure returns
 * TB_SHADOW_JOURNAL_ERROR. Otherwise writes and fsyncs one record and returns
 * TB_SHADOW_JOURNAL_OK. */
int tb_shadow_journal_append_decision(tb_shadow_journal *journal,
                                      const tb_shadow_decision_meta *meta,
                                      const tb_shadow_service_record *record,
                                      tb_shadow_decision_entry *saved);

/* Appends a hypothetical, non-executable outcome linked to an earlier
 * decision. The outcome cannot precede the decision or its allowed horizon.
 * Exact replay returns TB_SHADOW_JOURNAL_DUPLICATE; a conflicting duplicate
 * outcome returns TB_SHADOW_JOURNAL_ERROR. */
int tb_shadow_journal_append_outcome(tb_shadow_journal *journal,
                                     uint64_t decision_sequence,
                                     uint64_t outcome_ms,
                                     uint64_t outcome_quote_sequence,
                                     double outcome_price,
                                     double outcome_net_bps,
                                     tb_shadow_outcome_entry *saved);

/* Closes the handle, releasing the lock. Safe on an already closed handle. */
int tb_shadow_journal_close(tb_shadow_journal *journal);

/* Independently verifies an at-rest journal without creating or modifying it.
 * Returns 1 only when the header, record sizes, hash chain, decision invariants
 * and outcome links are all valid. */
int tb_shadow_journal_verify(const char *path, tb_shadow_journal_summary *summary);

#endif
