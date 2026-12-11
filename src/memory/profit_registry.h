#ifndef TB_PROFIT_REGISTRY_H
#define TB_PROFIT_REGISTRY_H
#include "profit_ledger.h"
#include "model_gate.h"
/* Immutable trusted catalog, sorted by (domain, level, bins). Slot = row+1.
 * IDs are supplied by the external forest registry, not computed from keys. */
typedef struct { uint32_t domain,level,root; uint64_t node; int32_t bins[474]; } tb_pr_row;
typedef struct tb_pr tb_pr;
int tb_pr_keys(a4n_key k,const a4t_tensor *t,tb_pr_row out[5]);
/* Catalog is frozen byte-for-byte on disk; no automatic registration or remap. */
tb_pr *tb_pr_open(int dirfd,int create,uint64_t id,const tb_pr_row *rows,size_t n,size_t max_proposals);
void tb_pr_close(tb_pr *p);
int tb_pr_state(const tb_pr *p,tb_pl_status *out);
int tb_pr_reconcile(tb_pr *p,uint64_t events,uint64_t settlements,uint64_t open);
int tb_pr_propose(tb_pr *p,uint64_t id,uint64_t generation,a4n_key k,const a4t_tensor *t);
int tb_pr_settle(tb_pr *p,uint64_t id,uint64_t seq,uint64_t close,double net);
/* Returns finest eligible level or -1. Evidence is not a probability. */
int tb_pr_lookup(const tb_pr *p,a4n_key k,const a4t_tensor *t,uint64_t ttl,uint64_t min_count,unsigned min_level,tb_pl_evidence *out);
#endif
