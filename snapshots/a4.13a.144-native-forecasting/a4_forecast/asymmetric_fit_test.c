#include "asymmetric_fit.h"
#include <assert.h>
#include <stdio.h>
#define N 6000
int main(void){
 static double r[N],copy[N];unsigned s=1;
 for(size_t i=0;i<N;i++){s=s*1664525u+1013904223u;r[i]=((double)(s>>8)/16777216.-.5)*(1+(i/240)%3);if(i%1300==0)r[i]=NAN;copy[i]=i<3500?r[i]:r[i]*100;}
 a4_asym_cut c={.13,.45};size_t expected=0;
 for(int kind=0;kind<3;kind++){
  a4_asym_model m,k;assert(a4_asym_fit(r,3500,30,c,-1,kind,1e-9,&m));assert(a4_asym_fit(copy,3500,30,c,-1,kind,1e-9,&k));
  assert(m.alpha==k.alpha&&m.beta==k.beta&&m.gamma==k.gamma&&m.anchor==k.anchor&&m.variance==k.variance);
  double loss,scale,ratio;size_t n;assert(a4_asym_eval(r,3500,4800,c,-1,m,1,&loss,&scale,&n));
  assert(a4_asym_eval(r,4800,N,c,-1,m,scale,&loss,&ratio,&n));assert(isfinite(loss));if(kind==0)expected=n;else assert(n==expected);
  printf("model=%d holdout_origins=%zu QLIKE=%.6f\n",kind,n,loss);
 }
 a4_asym_model m;assert(!a4_asym_fit(r,100,60,c,-1,0,1e-9,&m));assert(!a4_asym_fit(r,3500,30,c,-1,3,1e-9,&m));
 puts("A4.13A.146 offline fit checks PASS");return 0;
}
