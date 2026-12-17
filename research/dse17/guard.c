#include "guard.h"
#include <limits.h>
#define RECOVERY 8u
void guard_init(guard *g){ *g=(guard){.frozen=true}; }
static bool healthy(evidence e){return e.fresh && e.valid && !e.collapse && !e.shock && e.spread_ok && e.risk_bound_ok && e.reconcile_ok && e.market==NORMAL;}
bool guard_update(guard *g,evidence e,bool reset){
 if(g->epoch==UINT64_MAX){g->frozen=true;g->healthy=0;return false;}
 ++g->epoch;g->used=false;
 bool ordered=e.seq>g->last_seq && (g->last_seq==0 || e.seq-g->last_seq==1);
 if(e.seq>g->last_seq)g->last_seq=e.seq;
 if(!ordered || !healthy(e)){g->frozen=true;g->healthy=0;return false;}
 if(g->healthy<RECOVERY)++g->healthy;
 if(g->frozen && g->healthy>=RECOVERY && reset)g->frozen=false;
 return !g->frozen;
}
permit guard_prepare(const guard *g,intent i,bool valid){
 return (permit){g->epoch,g->last_seq, !g->frozen && g->epoch!=UINT64_MAX && valid && !g->used && (i==ENTER||i==INCREASE), i};
}
bool guard_commit(guard *g,permit p,intent i,bool reducing){
 if(i==REDUCE||i==CANCEL_ENTRY)return reducing;
 bool allow=(i==ENTER||i==INCREASE) && p.action==i && p.authorized && !g->used && !g->frozen && g->epoch!=UINT64_MAX && p.epoch==g->epoch && p.seq==g->last_seq;
 if(allow)g->used=true;
 return allow;
}
