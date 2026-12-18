#ifndef TB_SHADOW_REPLAY_H
#define TB_SHADOW_REPLAY_H

#include "trading_bot/calendar_indicators.h"
#include "trading_bot/shadow_journal.h"
#include "trading_bot/shadow_service.h"

#define TB_SHADOW_REPLAY_ABI 1u
#define TB_SHADOW_REPLAY_MAX_SESSIONS 64u

enum {
  TB_SHADOW_REPLAY_INVALID = -1,
  TB_SHADOW_REPLAY_OK = 0,
  TB_SHADOW_REPLAY_INCOMPLETE = 1
};

typedef struct {
  uint64_t start_minute, end_minute;
  unsigned bar_basis; /* TB_QSEQ_BID, TB_QSEQ_ASK or TB_QSEQ_MID */
  uint32_t provider_id, feed_id, instrument_id, market_type_id;
  a4n_key key;
  uint32_t min_contiguous;
  uint64_t max_quote_age_ms, evidence_ttl_min;
  a4p_contract contract;
  uint64_t session_count;
  tb_open_interval sessions[TB_SHADOW_REPLAY_MAX_SESSIONS];
  unsigned char data_manifest_sha256[32];
  unsigned char plan_sha256[32];
} tb_shadow_replay_plan;

typedef struct {
  int status; /* TB_SHADOW_REPLAY_OK, _INCOMPLETE or _INVALID */
  uint64_t bars, eligible_origins, warmup_skips;
  uint64_t decisions, allowed, rejected, frozen;
  uint64_t outcomes, pending_outcomes;
  uint64_t first_origin, last_origin, completed_origin;
  uint64_t journal_sequence;
  unsigned char journal_head[32];
  unsigned char plan_sha256[32];
  unsigned char stream_sha256[32];
  unsigned char model_sha256[32];
  unsigned char policy_sha256[32];
  unsigned char config_sha256[32];
  unsigned char session_scope_sha256[32];
  uint32_t provider_id, feed_id, instrument_id, market_type_id;
  a4n_key key;
} tb_shadow_replay_summary;

/* Reads and validates a TBSHPLAN1 text plan. Computes the plan file SHA-256
 * and returns 1 only for a complete, well-formed, causally bounded plan. */
int tb_shadow_replay_load_plan(const char *path, tb_shadow_replay_plan *out);

/* SHA-256 of a regular file read without following symlinks. */
int tb_shadow_replay_sha256_file(const char *path, unsigned char out[32]);

/* Replays a verified TBQSEQ01 stream through the causal M1/calendar observer
 * into the read-only shadow pipeline. Decisions and later hypothetical
 * outcomes are appended to the durable journal. The component model is an
 * explicitly unqualified fixture; no authentic or trading claim is made. */
int tb_shadow_replay_tbq(const tb_shadow_replay_plan *plan,
                         const char *stream_path,
                         const char *journal_path,
                         tb_shadow_replay_summary *summary);

#endif
