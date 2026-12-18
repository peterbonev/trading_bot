#include "gbdt.h"
#include <assert.h>
#include <stdio.h>
#define N 3000
static unsigned seed=11;
static double u(void){seed=1664525u*seed+1013904223u;return (seed>>8)/16777216.;}
int main(void){
 static double x[N][2],net[N],p[N],mut[N][2];static unsigned char y[N];
 for(size_t i=0;i<N;i++){x[i][0]=u()*2-1;x[i][1]=u()*2-1;int positive=x[i][0]>.25||(x[i][0]>-.4&&x[i][1]>.2);net[i]=(positive?2.:-1.)+(u()-.5)*.8;y[i]=net[i]>0;memcpy(mut[i],x[i],sizeof x[i]);if(i>=1800)mut[i][0]+=100;}
 a4g_model m,k;assert(a4g_fit(&x[0][0],y,1800,2,32,.15,1,20,&m));assert(a4g_fit(&mut[0][0],y,1800,2,32,.15,1,20,&k));
 assert(m.bias==k.bias);for(size_t i=0;i<m.n;i++)for(int j=0;j<7;j++){assert(m.tree[i][j].feature==k.tree[i][j].feature&&m.tree[i][j].threshold==k.tree[i][j].threshold&&m.tree[i][j].value==k.tree[i][j].value);}
 for(size_t i=1800;i<N;i++)assert(a4g_predict(&m,x[i],p+i));
 a4g_policy pol;assert(a4g_select(p+1800,net+1800,600,60,&pol));assert(pol.accepted&&pol.net>0);
 size_t right=0,accept=0;double pnl=0,base=0,ll=0;for(size_t i=2400;i<N;i++){right+=(p[i]>=.5)==y[i];base+=net[i];ll-=y[i]?log(p[i]):log1p(-p[i]);if(p[i]>=pol.threshold){accept++;pnl+=net[i];}}
 assert(right>570&&pnl>base&&accept>0);
 double v;double bad[2]={NAN,0};assert(!a4g_predict(&m,bad,&v));m.tree[0][0].feature=32;assert(!a4g_predict(&m,x[0],&v));double neg[2]={-1,-1},probs[2]={.8,.9};assert(a4g_select(probs,neg,2,1,&pol)&&pol.accepted==0&&pol.threshold==2);assert(!a4g_fit(&x[0][0],y,30,2,32,.15,1,20,&k));
 printf("holdout=%d correct=%zu accepted=%zu accepted_net=%.6f all_net=%.6f logloss=%.6f\n",600,right,accept,pnl,base,ll/600);puts("GBDT checks PASS");return 0;
}
