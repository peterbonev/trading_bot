#include "guard.h"
#include <stdio.h>
#include <stdlib.h>
#include <assert.h>
static unsigned long checks;
#define CHECK(x) do{++checks;if(!(x)){fprintf(stderr,"FAIL %s:%d %s\n",__FILE__,__LINE__,#x);exit(1);}}while(0)
static evidence ok(uint64_t seq){return (evidence){seq,true,true,false,false,true,true,true,NORMAL};}
static void fault(evidence *e,unsigned bit){switch(bit){case 0:e->fresh=false;break;case 1:e->valid=false;break;case 2:e->collapse=true;break;case 3:e->shock=true;break;case 4:e->spread_ok=false;break;case 5:e->risk_bound_ok=false;break;case 6:e->reconcile_ok=false;break;case 7:e->market=UNKNOWN;break;case 8:e->market=DISASTER;break;}}
static void ready(guard *g){guard_init(g);for(unsigned n=1;n<=8;n++)CHECK(guard_update(g,ok(n),true)==(n==8));}
int main(void){
 for(unsigned mask=1;mask<512;mask++){
 guard g;ready(&g);permit p=guard_prepare(&g,ENTER,true);CHECK(!guard_commit(&g,p,INCREASE,false));CHECK(guard_commit(&g,p,ENTER,false));CHECK(!guard_commit(&g,p,ENTER,false));evidence e=ok(9);for(unsigned b=0;b<9;b++)if(mask&(1u<<b))fault(&e,b);
 CHECK(!guard_update(&g,e,true));CHECK(!guard_commit(&g,p,ENTER,false));CHECK(!guard_commit(&g,guard_prepare(&g,INCREASE,true),INCREASE,false));CHECK(guard_commit(&g,p,REDUCE,true));CHECK(!guard_commit(&g,p,REDUCE,false));CHECK(guard_commit(&g,p,CANCEL_ENTRY,true));CHECK(!guard_commit(&g,p,CANCEL_ENTRY,false));
 for(unsigned n=10;n<17;n++){CHECK(!guard_update(&g,ok(n),true));}CHECK(!guard_update(&g,ok(17),false));CHECK(guard_update(&g,ok(18),true));CHECK(!guard_commit(&g,p,ENTER,false));}
 guard g;ready(&g);permit p=guard_prepare(&g,ENTER,true);CHECK(guard_update(&g,ok(9),true));CHECK(!guard_commit(&g,p,ENTER,false));CHECK(!guard_update(&g,ok(9),true));CHECK(!guard_update(&g,ok(11),true));CHECK(!guard_update(&g,ok(10),true));g.epoch=UINT64_MAX;CHECK(!guard_update(&g,ok(12),true));CHECK(!guard_commit(&g,guard_prepare(&g,ENTER,true),ENTER,false));
 printf("component_checks=%lu\n",checks);
 for(unsigned seed=1;seed<=4;seed++){
 guard_init(&g);unsigned long normal=0,admitted=0,disaster=0,leaks=0,protected=0;uint64_t seq=0;unsigned r=seed;
 for(unsigned episode=0;episode<1000;episode++){
 r=1664525u*r+1013904223u;unsigned length=550+r%101;
 for(unsigned n=0;n<length+64;n++){
 evidence e=ok(++seq);bool bad=n>=length;
 if(bad){r=1664525u*r+1013904223u;fault(&e,r%9);}
 guard_update(&g,e,true);permit q=guard_prepare(&g,ENTER,true);bool a=guard_commit(&g,q,ENTER,false);
 if(bad){disaster++;leaks+=a;}else{normal++;admitted+=a;}
 protected+=guard_commit(&g,q,REDUCE,true);CHECK(!bad||!a);
 }}
 printf("seed=%u normal=%lu admits=%lu coverage=%.6f disaster=%lu leaks=%lu protective=%lu\n",seed,normal,admitted,100.0*admitted/normal,disaster,leaks,protected);
 }
 /* Deliberately indistinguishable future shock: no causal alarm at decision. */
 ready(&g);CHECK(guard_update(&g,ok(9),true));CHECK(guard_commit(&g,guard_prepare(&g,ENTER,true),ENTER,false));
 puts("unobservable_disaster_probe=admitted (recognition limitation)");
 printf("all_checks=%lu\n",checks);
}
