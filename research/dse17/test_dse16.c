#include "dse16.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
int main(void){
 double o[160]={0},t[10];for(size_t i=0;i<10;++i)t[i]=.6;
 assert(dse16_evaluate(o,160,t,10,0,-1)==DSE16_CLEAR);
 assert(dse16_evaluate(o,160,t,10,1,1)==DSE16_ECONOMIC);
 for(size_t i=0;i<10;++i){o[16*i]=20;o[16*i+4]=20;o[16*i+8]=20;o[16*i+12]=20;assert(dse16_evaluate(o,160,t,10,0,-1)==DSE16_DISASTER);o[16*i]=o[16*i+4]=o[16*i+8]=o[16*i+12]=0;}
 for(size_t i=0;i<160;++i){o[i]=NAN;assert(dse16_evaluate(o,160,t,10,0,-1)==DSE16_INVALID);o[i]=0;}
 for(size_t i=0;i<10;++i){t[i]=INFINITY;assert(dse16_evaluate(o,160,t,10,0,-1)==DSE16_INVALID);t[i]=.6;}
 assert(dse16_evaluate(o,159,t,10,0,-1)==DSE16_INVALID);
 assert(dse16_evaluate(o,160,t,9,0,-1)==DSE16_INVALID);
 assert(dse16_evaluate(NULL,160,t,10,0,-1)==DSE16_INVALID);
 assert(dse16_evaluate(o,160,NULL,10,0,-1)==DSE16_INVALID);
 assert(dse16_evaluate(o,160,t,10,2,-1)==DSE16_INVALID);
 assert(dse16_evaluate(o,160,t,10,0,NAN)==DSE16_INVALID);
 guard g;guard_init(&g);
 assert(!dse16_prepare(&g,ENTER,true,o,160,t,10,0,-1).authorized);
 for(unsigned i=1;i<=8;++i){evidence e={.seq=i,.fresh=true,.valid=true,.spread_ok=true,.risk_bound_ok=true,.reconcile_ok=true,.market=NORMAL};guard_update(&g,e,true);}
 permit p=dse16_prepare(&g,ENTER,true,o,160,t,10,0,-1);assert(p.authorized);
 assert(!dse16_prepare(&g,ENTER,false,o,160,t,10,0,-1).authorized);
 assert(!dse16_prepare(&g,ENTER,true,o,160,t,10,0,1).authorized);
 evidence fault={.seq=9,.fresh=true,.valid=true,.spread_ok=true,.risk_bound_ok=true,.reconcile_ok=true,.market=DISASTER};guard_update(&g,fault,true);
 assert(!guard_commit(&g,p,ENTER,false));
 assert(!dse16_prepare(&g,ENTER,true,o,160,t,10,0,-1).authorized);
 assert(guard_commit(&g,p,REDUCE,true));
 puts("DSE16 all ten family vetoes, malformed evidence, frozen guard, stale permit and protective exit PASS");
}
