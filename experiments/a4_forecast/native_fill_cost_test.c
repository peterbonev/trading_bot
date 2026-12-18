#include "native_fill_cost.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>

static int near(double a,double b) { return fabs(a-b)<1e-10; }
int main(void) {
    tb_fill_quote q[]={{1,100,99,100,5,5},{2,200,109,110,5,5},{3,200,111,112,5,5}};
    tb_fill_anchor a={1,100,100}, b={3,200,111};
    uint64_t s[]={150}; tb_funding_event f[]={{150,.01,105}};
    tb_fill_cost r={0};
#define RUN(D,Q) tb_native_fill_cost(q,3,a,b,D,Q,.001,.001,90,210,s,1,f,1,&r)
    assert(RUN(1,2)); assert(near(r.gross,22)&&near(r.fees,.422)&&near(r.funding,-2.1)&&near(r.net,19.478));
    b.ordinal=2; assert(!RUN(1,2)); b.ordinal=3;
    b.ms=201; assert(!RUN(1,2)); b.ms=200;
    assert(!RUN(1,6));
    s[0]=f[0].ms=200; assert(!RUN(1,2)); s[0]=f[0].ms=150;
    f[0].ms=151; assert(!RUN(1,2)); f[0].ms=150;
    q[2].ordinal=2; assert(!RUN(1,2)); q[2].ordinal=3;
    a.price=99; b.price=112; assert(RUN(-1,2)); assert(near(r.funding,2.1)&&near(r.net,-24.322));
    a.price=100; b.price=111; q[2].bid_qty=1; assert(!RUN(1,2)); q[2].bid_qty=5;
    assert(!tb_native_fill_cost(q,3,a,b,1,2,.001,.001,90,210,s,1,f,0,&r));
    puts("10 native fill/cost scenarios PASS");
    return 0;
}
