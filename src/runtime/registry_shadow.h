#ifndef TB_REGISTRY_SHADOW_H
#define TB_REGISTRY_SHADOW_H
#include "observed_shadow.h"
#include "registry_router.h"
/* Signature is Ed25519 over the canonical 32-byte manifest digest. The public
 * key must be pinned independently. Signed identities are not upstream proof. */
int tb_rs_manifest_digest(uint64_t ledger_id,const tb_pr_row *rows,size_t seed,size_t n,size_t max_slots,size_t max_proposals,unsigned char out[32]);
typedef struct tb_rs tb_rs;
tb_rs *tb_rs_open(int dirfd,int create,uint64_t ledger_id,const tb_pr_row *rows,size_t seed,size_t n,size_t max_slots,size_t max_proposals,const unsigned char pub[32],const unsigned char signature[64]);
void tb_rs_close(tb_rs *s);
int tb_rs_state(const tb_rs *s,tb_pl_status *out);
int tb_rs_reconcile(tb_rs *s,uint64_t events,uint64_t settlements,uint64_t open);
/* Single writer, one outstanding shadow proposal. No legacy lookup callback.
 * Account, model, calibration, observer and net outcomes remain trusted inputs. */
typedef struct {
 const tb_observer *observer; unsigned min_contiguous;
 const a4g_model *model; a4n_key key; const tb_pr_calibration *cal;
 tb_quote quote; uint64_t now_ms,max_quote_age_ms,evidence_ttl_min;
 const a4p_account *account; const a4p_policy *policy; const a4p_contract *contract;
} tb_rs_request;
typedef struct { uint64_t id,origin,generation; a4p_order order; } tb_rs_result;
/* ACCEPT is returned only after durable identity proposal append. No orders. */
int tb_rs_submit(tb_rs *s,const tb_rs_request *q,tb_rs_result *out);
int tb_rs_settle(tb_rs *s,uint64_t id,uint64_t seq,uint64_t close,double net);
#endif
