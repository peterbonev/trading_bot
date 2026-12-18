#ifndef TB_PROFIT_LEDGER_H
#define TB_PROFIT_LEDGER_H
#include <stdint.h>
#include <stddef.h>
#define TB_PL_LEVELS 5u
#define TB_PL_RECORD 192u
/* Root/node identity is independent of slot and byte offset. The trusted
 * external registry assigns unique dense slots, never derived from a hash. */
typedef struct { uint64_t slot,node; uint32_t root; } tb_pl_ref;
typedef struct { uint64_t events,settlements,proposals,open; unsigned losses,halted; } tb_pl_status;
typedef struct { uint64_t count,asof; double min_net; } tb_pl_evidence;
typedef struct tb_pl tb_pl;
/* Single-writer cold path. Explicit exclusive creation; existing open never
 * repairs a damaged file. Caller owns dirfd, trusted ledger ID and limits. */
tb_pl *tb_pl_open(int dirfd,int create,uint64_t ledger_id,size_t max_slots,size_t max_proposals);
void tb_pl_close(tb_pl *p);
int tb_pl_state(const tb_pl *p,tb_pl_status *out);
/* Shadow-only reconciliation; expected watermark comes from independent audit.
 * Does not authenticate broker state or authorize an actual order. */
int tb_pl_reconcile(tb_pl *p,uint64_t events,uint64_t settlements,uint64_t open);
int tb_pl_admission(const tb_pl *p);
int tb_pl_propose(tb_pl *p,uint64_t id,uint64_t origin,uint64_t generation,const tb_pl_ref refs[TB_PL_LEVELS]);
int tb_pl_settle(tb_pl *p,uint64_t id,uint64_t seq,uint64_t close,double net);
/* O(1) direct slot lookup. Only fresh positive evidence; not a probability. */
int tb_pl_lookup(const tb_pl *p,tb_pl_ref ref,uint64_t origin,uint64_t ttl,uint64_t min_count,tb_pl_evidence *out);
int tb_pl_audit(const tb_pl *p,int (*check)(void *,const tb_pl_ref[5]),void *ctx);
#endif
