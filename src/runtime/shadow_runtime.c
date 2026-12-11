#define _POSIX_C_SOURCE 200809L
#include "shadow_runtime.h"
int tb_shadow_evaluate(const tb_shadow_request *q, tb_shadow_result *out) {
    if (!out) return A4N_REJECT;
    *out = (tb_shadow_result){0};
    if (!q || !q->journal || !a4j_admission_open(q->journal)) return A4N_FLATTEN;
    const a4j_state *s = &q->journal->s;
    if (s->losses >= 3) return A4N_FLATTEN;
    if (!q->bars || q->bar_count != 61 || !q->snapshot || !q->account ||
        !q->now_ms || !q->max_quote_age_ms ||
        !tb_quote_fresh(&q->quote, q->now_ms, q->max_quote_age_ms)) return A4N_REJECT;
    uint64_t now = q->now_ms / 60000;
    if (s->last_time > now || q->quote.timestamp_ms / 60000 != now ||
        q->snapshot->at != now || !isfinite(q->account->equity) || q->account->equity <= 0 ||
        !isfinite(q->account->used_margin)) return A4N_REJECT;
    if (q->account->halted) return A4N_FLATTEN;
    a4t_tensor tensor;
    if (!a4t_build(q->bars, &tensor) || tensor.origin != now) return A4N_REJECT;
    a4n_router router = {s->last_seq, s->losses, s->halted};
    a4b_plan plan;
    /* Geometry and sizing precede NN admission so the margin gate sees proposed exposure. */
    if (!a4n_key_ok(q->key) || (q->key.instrument < 2 && q->key.regime != 2) ||
        !a4b_geometry(q->snapshot, q->quote.bid, q->quote.ask, &plan)) return A4N_REJECT;
    a4p_order order;
    if (!a4p_size(q->account, q->policy, q->contract, q->key, &plan, now, &order)) return A4N_REJECT;
    double margin = (q->account->used_margin + q->account->reserved_margin + order.margin) / q->account->equity;
    int rc = a4b_shadow(&router, q->model, q->key, &tensor, q->snapshot, now,
                        q->quote.bid, q->quote.ask, q->evidence_ttl_min, margin,
                        q->lookup, q->lookup_ctx, &plan);
    if (rc != A4N_ACCEPT) return rc;
    double raw[A4G_FEATURES];
    if (!a4g_flat(&tensor, raw) || !a4g_fingerprint(q->key, raw, out->fingerprint)) {
        *out = (tb_shadow_result){0}; return A4N_REJECT;
    }
    out->order = order;
    return A4N_ACCEPT;
}
