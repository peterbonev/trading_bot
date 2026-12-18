#ifndef TB_SHADOW_RUNTIME_H
#define TB_SHADOW_RUNTIME_H
#include "trading_bot/quote.h"
#include "portfolio_guard.h"
#include "settlement_journal.h"
/* Read-only native shadow orchestration. Caller owns serialized journal,
 * authenticated snapshots, model and evidence; no reservation or order I/O. */
typedef struct {
    const a4j *journal;
    const a4g_model *model;
    a4n_key key;
    const a4t_bar *bars;
    size_t bar_count;
    const a4b_snapshot *snapshot;
    tb_quote quote;
    uint64_t now_ms, max_quote_age_ms, evidence_ttl_min;
    const a4p_account *account;
    const a4p_policy *policy;
    const a4p_contract *contract;
    a4g_lookup lookup;
    void *lookup_ctx;
} tb_shadow_request;
typedef struct { a4p_order order; unsigned char fingerprint[32]; } tb_shadow_result;
/* A4N_ACCEPT is a preview only. Result is zeroed on every rejection. */
int tb_shadow_evaluate(const tb_shadow_request *request, tb_shadow_result *out);
#endif
