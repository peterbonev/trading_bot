#include "guard.h"
#include <math.h>
static int prob(double x){return isfinite(x)&&x>=0&&x<=1;}
decision dse_guard(const observation *o){
    const decision bad={HOLD,INVALID};
    if(!o || !prob(o->agreement)||!prob(o->reliability)||!isfinite(o->spread)||!isfinite(o->spread_limit)||o->spread<0||o->spread_limit<=0||o->proposal<0||o->proposal>2) return bad;
    for(size_t a=0;a<3;a++) if(!isfinite(o->lower[a])||!isfinite(o->upper[a])||o->lower[a]>o->upper[a]) return bad;
    if(o->lower[0]!=0||o->upper[0]!=0) return bad;
    if(o->proposal==HOLD) return (decision){HOLD,BASE_HOLD};
    if(o->spread>o->spread_limit) return (decision){HOLD,SPREAD};
    if(o->agreement<0.60 || o->reliability<0.60) return (decision){HOLD,AMBIGUOUS};
    if(o->lower[o->proposal]<=0) return (decision){HOLD,NONPOSITIVE};
    return (decision){o->proposal,OK};
}
