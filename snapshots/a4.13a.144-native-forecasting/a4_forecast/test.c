#include "forecast.h"
#include <assert.h>
#include <stdio.h>
#define CLOSE(a,b) assert(fabs((a)-(b))<1e-10)
int main(void){
 double r[60],b[5]={0,.25,.25,.25,.25},v,n,m;for(int i=0;i<60;i++)r[i]=2;
 assert(a4_har(r,b,1e-9,&v));CLOSE(v,4);r[0]=NAN;assert(!a4_har(r,b,1e-9,&v));
 assert(a4_garch(4,2,.4,.1,.8,30,&n,&m));CLOSE(n,4);CLOSE(m,4);assert(!a4_garch(4,2,.4,.2,.8,30,&n,&m));
 const double p[3]={1,0,0},t[3][3]={{.8,.1,.1},{.1,.8,.1},{.1,.1,.8}},l[3]={1,2,1};double o[3];
 assert(a4_hmm(p,t,l,o));CLOSE(o[0],.8/1.1);CLOSE(o[1],.2/1.1);CLOSE(o[2],.1/1.1);const double zero[3]={0};assert(!a4_hmm(p,t,zero,o));
 a4_kstate k={0,1,1,0,1};assert(a4_kalman(&k,1,1,.1,.2));CLOSE(k.level,1);CLOSE(k.velocity,1);assert(!a4_kalman(&k,NAN,1,.1,.2));
 double x[1]={2},coef[6]={-1,.5,0,.5,1,.5};assert(a4_quantiles(x,1,coef,o));CLOSE(o[0],0);CLOSE(o[1],1);CLOSE(o[2],2);coef[0]=10;assert(!a4_quantiles(x,1,coef,o));
 for(int i=0;i<8;i++)assert(a4_evidence_allowed(i&1,(i>>1)&1,(i>>2)&1)==(i==7));
 puts("A4 native model smoke checks PASS");return 0;
}
