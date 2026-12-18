#include "dse17.h"
#include <assert.h>
#include <float.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
int main(void){
 float raw[DSE8_INPUT]={0},mu[DSE8_INPUT]={0},sd[DSE8_INPUT];double x[DSE8_INPUT],t[10];
 double *bank=calloc(DSE16_EXPERTS*DSE8_WEIGHTS,sizeof(double));assert(bank);
 for(size_t i=0;i<DSE8_INPUT;++i){sd[i]=1;raw[i]=(i>=2232&&i<2562)?1:0;}
 for(size_t i=0;i<10;++i)t[i]=.6;
 raw[0]=100;raw[1]=-100;raw[2]=1.25f;sd[2]=.5f;
 assert(dse17_normalize(raw,DSE8_INPUT,mu,sd,DSE8_INPUT,x,DSE8_INPUT));assert(x[0]==8&&x[1]==-8&&x[2]==2.5&&x[2232]==1);
 for(size_t i=0;i<DSE8_INPUT;++i){float save=raw[i];raw[i]=NAN;assert(!dse17_normalize(raw,DSE8_INPUT,mu,sd,DSE8_INPUT,x,DSE8_INPUT));for(size_t j=0;j<DSE8_INPUT;++j)assert(x[j]==0);raw[i]=save;}
 for(size_t i=0;i<DSE8_INPUT;++i){sd[i]=0;assert(!dse17_normalize(raw,DSE8_INPUT,mu,sd,DSE8_INPUT,x,DSE8_INPUT));sd[i]=1;mu[i]=INFINITY;assert(!dse17_normalize(raw,DSE8_INPUT,mu,sd,DSE8_INPUT,x,DSE8_INPUT));mu[i]=0;}
 float temp=raw[0];raw[0]=FLT_MAX;mu[0]=-FLT_MAX;assert(!dse17_normalize(raw,DSE8_INPUT,mu,sd,DSE8_INPUT,x,DSE8_INPUT));raw[0]=temp;mu[0]=0;
 assert(!dse17_normalize(NULL,DSE8_INPUT,mu,sd,DSE8_INPUT,x,DSE8_INPUT));assert(!dse17_normalize(raw,DSE8_INPUT-1,mu,sd,DSE8_INPUT,x,DSE8_INPUT));assert(!dse17_normalize(raw,DSE8_INPUT,mu,sd,DSE8_INPUT-1,x,DSE8_INPUT));
 #define ARGS bank,DSE16_EXPERTS*DSE8_WEIGHTS,raw,DSE8_INPUT,mu,sd,DSE8_INPUT,t,10,0,-1
 assert(dse17_raw_evaluate(ARGS)==DSE16_CLEAR);
 for(size_t i=2232;i<2562;++i){raw[i]=.5f;assert(!dse17_normalize(raw,DSE8_INPUT,mu,sd,DSE8_INPUT,x,DSE8_INPUT));raw[i]=0;assert(dse17_raw_evaluate(ARGS)==DSE16_INVALID);raw[i]=1;}
 guard g;guard_init(&g);assert(!dse17_raw_prepare(&g,ENTER,true,ARGS).authorized);
 for(unsigned i=1;i<=8;++i){evidence e={.seq=i,.fresh=true,.valid=true,.spread_ok=true,.risk_bound_ok=true,.reconcile_ok=true,.market=NORMAL};guard_update(&g,e,true);}
 permit p=dse17_raw_prepare(&g,ENTER,true,ARGS);assert(p.authorized);assert(!dse17_raw_prepare(&g,ENTER,false,ARGS).authorized);
 raw[2232]=0;assert(!dse17_raw_prepare(&g,ENTER,true,ARGS).authorized);
 evidence fault={.seq=9,.fresh=true,.valid=true,.spread_ok=true,.risk_bound_ok=true,.reconcile_ok=true,.market=DISASTER};guard_update(&g,fault,true);assert(!guard_commit(&g,p,ENTER,false));assert(guard_commit(&g,p,REDUCE,true));free(bank);
 puts("DSE17 input normalization, all-feature missing/invalid evidence, freeze guard, stale permit and reducing exit PASS");
}
