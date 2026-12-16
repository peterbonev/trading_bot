#include "temporal.h"
#include <math.h>
static int prob(double x){return isfinite(x)&&x>=0.0&&x<=1.0;}
dse5_result dse5_guard(const dse5_evidence *e, uint64_t origin, uint64_t generation, uint64_t now){
    dse5_result r={{HOLD,INVALID},HOLD,DSE5_INVALID_EVIDENCE,0};
    if(!e||!generation||e->generation!=generation||e->origin!=origin||origin<DSE5_WINDOW-1||!e->valid_until)return r;
    if(now>e->valid_until){r.why=DSE5_EXPIRED;return r;}
    for(unsigned i=0;i<DSE5_WINDOW;i++){
        const dse5_frame *f=&e->history[i];
        if(f->origin!=origin-(DSE5_WINDOW-1-i)||f->generation!=generation||!prob(f->agreement)||!prob(f->reliability))return r;
        unsigned pos=0,neg=0;
        for(unsigned j=0;j<DSE5_SCALES;j++){
            double x=f->direction[j];
            if(!isfinite(x)||x< -1.0||x>1.0)return r;
            pos+=(x>=.15);neg+=(x<=-.15);
        }
        r.degraded+=(f->agreement<.60||f->reliability<.60||(pos&&neg));
    }
    const dse5_frame *last=&e->history[DSE5_WINDOW-1];
    if(last->agreement!=e->current.agreement||last->reliability!=e->current.reliability)return r;
    r.base=dse_guard(&e->current);r.why=DSE5_BASE;
    if(r.base.selected==HOLD)return r;
    if(r.degraded>=3){r.why=DSE5_DEGRADATION;return r;}
    r.selected=r.base.selected;return r;
}
