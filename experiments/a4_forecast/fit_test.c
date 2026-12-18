#include "fit.h"
#include <assert.h>
#include <stdio.h>
#define N 12000
int main(void){
 static double r[N],copy[N];unsigned s=1;
 for(size_t i=0;i<N;i++){s=s*1664525u+1013904223u;double u=(double)(s>>8)/16777216.;r[i]=(u-.5)*(1+(i/240)%3);if(i%1300==0)r[i]=NAN;}
 memcpy(copy,r,sizeof r);for(size_t i=7000;i<N;i++)copy[i]*=100;
 a4_cut c,d;assert(a4_thresholds(r,7000,&c));assert(a4_thresholds(copy,7000,&d));assert(c.low==d.low&&c.high==d.high);
 for(unsigned h=5;h<=60;h=h==5?15:h==15?30:h==30?60:61){
  for(int regime=-1;regime<3;regime++){
   a4_fit m,k;assert(a4_fit_models(r,7000,h,c,regime,1e-9,.01,&m));assert(a4_fit_models(copy,7000,h,c,regime,1e-9,.01,&k));
   assert(m.alpha==k.alpha&&m.beta==k.beta&&m.omega==k.omega&&m.count==k.count);for(int j=0;j<5;j++)assert(m.b[j]==k.b[j]);
   a4_scores one={1,1,1,1},loss,scale,ignored;size_t n;
   assert(a4_evaluate(r,7000,9500,c,regime,&m,one,&loss,&scale,&n));
   assert(a4_evaluate(r,9500,N,c,regime,&m,scale,&loss,&ignored,&n));assert(n&&isfinite(loss.har)&&isfinite(loss.garch));
  }
 }
 a4_fit m;assert(!a4_fit_models(r,100,60,c,0,1e-9,.01,&m));assert(!a4_fit_models(r,7000,0,c,0,1e-9,.01,&m));
 double x[5],y,v;assert(!a4_origin(r,1301,30,1e-9,x,&y,&v));assert(!a4_origin(r,1280,30,1e-9,x,&y,&v));
 puts("A4.13A.145: 16 fit/holdout configurations, suffix invariance, gap and invalid-input checks PASS");return 0;
}
