#include "quantile.h"
#include <assert.h>
#include <stdio.h>
#define N 6000
int main(void){
 static double x[N],y[N],e[N],mut[N];unsigned seed=7;
 for(size_t i=0;i<N;i++){seed=1664525u*seed+1013904223u;x[i]=4*((seed>>8)/16777216.-.5);seed=1664525u*seed+1013904223u;double noise=2*((seed>>8)/16777216.-.5);y[i]=2+3*x[i]+noise;e[i]=expm1(1+.2*x[i]+.1*noise);mut[i]=i<3600?y[i]:y[i]+1000;}
 a4q_model m,k,z;assert(a4q_fit(x,y,3600,1,0,20,&m));assert(a4q_fit(x,mut,3600,1,0,20,&k));assert(m.w[0]==k.w[0]&&m.b[0]==k.b[0]&&m.b[1]==k.b[1]&&m.b[2]==k.b[2]);assert(fabs(m.w[0]/m.scale[0]-3)<.05);
 a4q_metrics s;assert(a4q_score(&m,x+4800,y+4800,1200,&s));assert(s.interval>.86&&s.interval<.94);printf("terminal: holdout=%zu interval=%.4f pinball=%.5f/%.5f/%.5f\n",s.n,s.interval,s.pinball[0],s.pinball[1],s.pinball[2]);
 assert(a4q_fit(x,e,3600,1,1,20,&z));assert(a4q_score(&z,x+4800,e+4800,1200,&s));assert(s.interval>.86&&s.interval<.94);printf("excursion: holdout=%zu interval=%.4f pinball=%.5f/%.5f/%.5f\n",s.n,s.interval,s.pinball[0],s.pinball[1],s.pinball[2]);
 double p[3],v=-100;assert(a4q_predict(&z,&v,p));assert(p[0]==0&&p[1]==0&&p[2]==0);v=NAN;assert(!a4q_predict(&z,&v,p));z.b[0]=z.b[2]+1;v=0;assert(!a4q_predict(&z,&v,p));assert(!a4q_fit(x,y,30,1,0,20,&k));
 a4q_bar b[]={{1,100,100,100,100},{2,100,105,98,103},{3,103,106,96,101}};a4q_target l,r;assert(a4q_targets(b,3,1,2,1,&l)&&a4q_targets(b,3,1,2,-1,&r));assert(l.terminal==-r.terminal&&l.mfe==r.mae&&l.mae==r.mfe);b[2].minute=4;assert(!a4q_targets(b,3,1,2,1,&l));b[2].minute=3;b[2].low=104;assert(!a4q_targets(b,3,1,2,1,&l));assert(!a4q_targets(b,3,1,3,1,&l));
 puts("A4.13A.149 quantile fit, causal prefix, holdout and excursion checks PASS");return 0;
}
