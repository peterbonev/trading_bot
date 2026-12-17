#ifndef DSE12_GUARD_H
#define DSE12_GUARD_H
#include <stdint.h>
#include <stdbool.h>
typedef enum { UNKNOWN=0, NORMAL=1, DISASTER=2 } regime;
typedef enum { HOLD=0, ENTER=1, INCREASE=2, REDUCE=3, CANCEL_ENTRY=4 } intent;
typedef struct { uint64_t seq; bool fresh, valid, collapse, shock, spread_ok, risk_bound_ok, reconcile_ok; regime market; } evidence;
typedef struct { bool frozen, used; uint64_t last_seq, epoch; unsigned healthy; } guard;
typedef struct { uint64_t epoch, seq; bool authorized; intent action; } permit;
void guard_init(guard *g);
bool guard_update(guard *g, evidence e, bool reset_authorized);
permit guard_prepare(const guard *g, intent i, bool proposal_valid);
bool guard_commit(guard *g, permit p, intent i, bool independently_risk_reducing);
#endif
