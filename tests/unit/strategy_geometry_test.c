#include "trading_bot/strategy_geometry.h"

#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>

static const double canonical[TB_HARMONIC_PATTERNS][5]={
 {200.,300.,238.2,287.64,221.4},
 {200.,300.,255.,288.75,211.4},
 {200.,300.,221.4,271.704,173.},
 {200.,300.,238.2,292.9548,138.2},
 {200.,300.,211.4,282.28,138.2},
 {200.,300.,261.8,292.36,187.}
};

static void points(tb_swing_point out[5],const double price[5],uint64_t first,unsigned reflected){
 for(unsigned i=0;i<5;i++)out[i]=(tb_swing_point){reflected?500.-price[i]:price[i],first+i*10};
}

static void harmonic_contracts(void){
 const char *names[TB_HARMONIC_PATTERNS]={"gartley","bat","butterfly","crab","deep_crab","alternate_bat"};
 tb_harmonic_band bands[4];
 for(unsigned k=0;k<TB_HARMONIC_PATTERNS;k++){
  unsigned pattern=1u<<k;
  assert(tb_harmonic_spec(pattern,bands)&&!strcmp(tb_harmonic_name(pattern),names[k]));
  for(unsigned i=0;i<4;i++)assert(isfinite(bands[i].lo)&&isfinite(bands[i].hi)&&bands[i].lo>0&&bands[i].lo<=bands[i].hi);
  tb_swing_point up[5],down[5];points(up,canonical[k],1000,0);points(down,canonical[k],1000,1);
  tb_harmonic_match m,n;
  assert(tb_harmonic_evaluate(up,.01,2000,&m)&&m.pattern_mask==pattern&&m.direction==1);
  assert(m.valid_from==1040&&m.valid_until==2000);
  assert(tb_harmonic_evaluate(down,.01,2000,&n)&&n.pattern_mask==pattern&&n.direction==-1);
  for(unsigned i=0;i<4;i++)assert(fabs(m.ratio[i]-n.ratio[i])<1e-12);
  tb_swing_point transformed[5];for(unsigned i=0;i<5;i++)transformed[i]=(tb_swing_point){up[i].price*2.5+1000,up[i].at};
  tb_harmonic_match scaled;assert(tb_harmonic_evaluate(transformed,.01,2000,&scaled)&&scaled.pattern_mask==pattern);
  assert(tb_harmonic_equivalent(&m,&scaled,1e-12));assert(!tb_harmonic_equivalent(&m,&n,1e-12));assert(!tb_harmonic_equivalent(&m,&scaled,-1));
 }
 assert(!tb_harmonic_spec(0,bands)&&!tb_harmonic_spec(1u<<9,bands)&&!tb_harmonic_spec(TB_HP_GARTLEY|TB_HP_BAT,bands));
 assert(!bands[0].lo&&!tb_harmonic_name(0)&&!tb_harmonic_name(1u<<9));

 tb_swing_point p[5];points(p,canonical[0],1000,0);tb_harmonic_match m={.pattern_mask=99};
 assert(!tb_harmonic_evaluate(NULL,.01,2000,&m)&&m.pattern_mask==0);
 assert(!tb_harmonic_evaluate(p,.01,2000,NULL));
 p[2].at=p[1].at;assert(!tb_harmonic_evaluate(p,.01,2000,&m));points(p,canonical[0],1000,0);
 p[2].price=0;assert(!tb_harmonic_evaluate(p,.01,2000,&m));points(p,canonical[0],1000,0);
 assert(!tb_harmonic_evaluate(p,-.01,2000,&m)&&!tb_harmonic_evaluate(p,.251,2000,&m)&&!tb_harmonic_evaluate(p,.01,1040,&m));
 p[2].price=300;assert(!tb_harmonic_evaluate(p,.01,2000,&m));points(p,canonical[0],1000,0);
 p[4].price=230;assert(!tb_harmonic_evaluate(p,.01,2000,&m));points(p,canonical[0],1000,0);
 p[4].price=240;assert(!tb_harmonic_evaluate(p,.01,2000,&m));
}

static void fibonacci_contracts(void){
 tb_swing_point origin={100.,100},terminus={120.,200};tb_fib_level r,rev,e;
 assert(tb_fib_retracement(&origin,&terminus,.618,300,&r));
 assert(r.kind==TB_FIB_RETRACEMENT&&r.direction==1&&r.valid_from==200&&r.valid_until==300);
 assert(fabs(r.level-107.64)<1e-12&&r.ratio==.618);
 tb_swing_point r_origin={120.,200},r_terminus={100.,300};
 assert(tb_fib_retracement(&r_origin,&r_terminus,1.-.618,400,&rev));
 assert(rev.direction==-1&&fabs(rev.level-r.level)<1e-12);
 assert(tb_fib_retracement(&origin,&terminus,0.,300,&r)&&r.level==120.);
 assert(tb_fib_retracement(&origin,&terminus,1.,300,&r)&&r.level==100.);
 assert(tb_fib_extension(&origin,&terminus,1.618,300,&e));
 assert(e.kind==TB_FIB_EXTENSION&&e.direction==1&&fabs(e.level-132.36)<1e-12);
 tb_swing_point down={120.,100},end={100.,200};
 assert(tb_fib_extension(&down,&end,1.272,300,&e)&&e.direction==-1&&fabs(e.level-94.56)<1e-12);

 tb_fib_level bad={.level=99};
 assert(!tb_fib_retracement(NULL,&terminus,.5,300,&bad)&&bad.level==0);
 assert(!tb_fib_retracement(&origin,&terminus,.5,300,NULL));
 assert(!tb_fib_retracement(&origin,&terminus,-.01,300,&bad));
 assert(!tb_fib_retracement(&origin,&terminus,1.01,300,&bad));
 assert(!tb_fib_retracement(&origin,&terminus,NAN,300,&bad));
 assert(!tb_fib_extension(&origin,&terminus,.99,300,&bad));
 assert(!tb_fib_extension(&origin,&terminus,1e308,300,&bad));
 assert(!tb_fib_retracement(&origin,&terminus,.5,200,&bad));
 tb_swing_point same={100.,200};assert(!tb_fib_retracement(&origin,&same,.5,300,&bad));
 tb_swing_point early={120.,99};assert(!tb_fib_retracement(&origin,&early,.5,300,&bad));
 tb_swing_point zero={0.,200};assert(!tb_fib_retracement(&origin,&zero,.5,300,&bad));
}

int main(void){
 harmonic_contracts();fibonacci_contracts();
 puts("M02.4 strategy geometry PASS: Fibonacci identities, six XABCD patterns, reflection/scale equivalence and invalid-input rejection");return 0;
}
