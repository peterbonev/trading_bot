#include "hmm.h"
#include <assert.h>
#include <stdio.h>
#define N 3600
#define EQ(a,b) assert(fabs((a)-(b))<1e-10)
int main(void){
 static double x[N],y[N];unsigned seed=7;int state=0;
 for(size_t i=0;i<N;i++){seed=1664525u*seed+1013904223u;double u=(seed>>8)/16777216.;if(u<.045)state=(state+1)%3;seed=1664525u*seed+1013904223u;double v=(seed>>8)/16777216.;x[i]=3*state+.6*(v-.5);if(i%487==0)x[i]=NAN;y[i]=i<2400?x[i]:x[i]+50;}
 a4h_model m,k;assert(a4h_fit(x,2400,30,&m));assert(a4h_fit(y,2400,30,&k));assert(a4h_valid(&m));
 for(int j=0;j<3;j++){EQ(m.pi[j],k.pi[j]);EQ(m.mu[j],k.mu[j]);EQ(m.var[j],k.var[j]);assert(fabs(m.mu[j]-3*j)<.1);for(int l=0;l<3;l++)EQ(m.t[j][l],k.t[j][l]);}
 a4h_filter f={0},g={0};size_t n=0,correct=0;for(size_t i=2400;i<N;i++){assert(a4h_update(&m,&f,x[i]));if(isnan(x[i])){assert(!f.ready);continue;}int best=0;for(int j=1;j<3;j++)if(f.p[j]>f.p[best])best=j;correct+=best==(int)round(x[i]/3);n++;assert(a4h_dist(f.p));}
 assert(correct*100>=95*n);assert(a4h_update(&m,&f,NAN));assert(a4h_update(&m,&f,6));assert(a4h_update(&m,&g,6));for(int j=0;j<3;j++)EQ(f.p[j],g.p[j]);
 double p[3],hit,d[3],q[3];assert(a4h_forecast(&m,&f,1,p,&hit,d));a4h_predict(&m,f.p,q);for(int j=0;j<3;j++){EQ(p[j],q[j]);EQ(d[j],1/(1-m.t[j][j]));}EQ(hit,p[2]);double h1=hit;assert(a4h_forecast(&m,&f,12,p,&hit,d));assert(hit>=h1&&hit<=1&&a4h_dist(p));
 double rr[3]={2,2,2},v;assert(a4h_logrv(rr,3,1e-9,&v));EQ(v,log(4));rr[1]=NAN;assert(!a4h_logrv(rr,3,1e-9,&v));assert(!a4h_update(&m,&f,INFINITY));assert(!a4h_forecast(&m,&f,0,p,&hit,d));assert(!a4h_fit(x,30,30,&k));
 printf("HMM holdout synthetic state recovery %zu/%zu; causal filter, gap, suffix, forecast checks PASS\n",correct,n);for(int j=0;j<3;j++)printf("state %d mean %.6f stay %.6f duration %.3f steps\n",j,m.mu[j],m.t[j][j],d[j]);return 0;
}
