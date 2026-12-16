#ifndef DSE4_GUARD_H
#define DSE4_GUARD_H
#include <stddef.h>
typedef enum { HOLD=0,LONG=1,SHORT=2 } action;
typedef enum { OK=0,BASE_HOLD,INVALID,SPREAD,AMBIGUOUS,NONPOSITIVE } reason;
typedef struct { double agreement, reliability, spread, spread_limit; double lower[3], upper[3]; action proposal; } observation;
typedef struct { action selected; reason why; } decision;
decision dse_guard(const observation *o);
#endif
