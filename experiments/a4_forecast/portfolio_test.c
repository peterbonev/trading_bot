#include "portfolio.h"
#include <assert.h>
#include <stdio.h>
#define N 6000
static unsigned seed=9;
static double noise(void){seed=1664525u*seed+1013904223u;return 2*((seed>>8)/16777216.-.5);}
int main(void){
 static a4p_row r[N],copy[N];double x[4]={0};
 for(size_t i=0;i<N;i++){double a=noise(),b=noise(),y[4]={.25*x[0]+.18*x[1]+a+.3*noise(),.2*x[1]+a+.3*noise(),.3*x[2]+b+.3*noise(),.2*x[3]+b+.3*noise()};memcpy(x,y,sizeof x);r[i].minute=i+1+(i>=2000?10:0);memcpy(r[i].r,x,sizeof x);if(i%997==0)r[i].r[1]=NAN;copy[i]=r[i];if(i>=3600)for(int j=0;j<4;j++)copy[i].r[j]*=100;}
 a4p_var v,k; a4p_pca p,q;assert(a4p_var_fit(r,3600,1,.001,&v)&&a4p_var_fit(copy,3600,1,.001,&k));assert(a4p_pca_fit(r,3600,&p)&&a4p_pca_fit(copy,3600,&q));assert(!memcmp(v.b,k.b,sizeof v.b));assert(!memcmp(p.cov,q.cov,sizeof p.cov));
 double trace=0;for(int i=0;i<4;i++){trace+=p.lambda[i];for(int j=0;j<4;j++){double dot=0,ev=0;for(int l=0;l<4;l++){dot+=p.vec[l][i]*p.vec[l][j];ev+=p.cov[j][l]/p.sd[j]/p.sd[l]*p.vec[l][i];}assert(fabs(dot-(i==j))<1e-9);assert(fabs(ev-p.lambda[i]*p.vec[j][i])<1e-9);}}assert(fabs(trace-4)<1e-9);
 double w[4]={1,1,0,0},f[4],risk,hedge,direct=0;assert(a4p_risk(&p,w,&risk,f));for(int i=0;i<4;i++)for(int j=0;j<4;j++)direct+=w[i]*p.cov[i][j]*w[j];assert(fabs(risk-direct)<1e-9);w[1]=-1;assert(a4p_risk(&p,w,&hedge,f)&&hedge<risk);
 double err=0,base=0;size_t n=0;for(size_t i=4800;i<N;i++){if(!a4p_good(r+i)||!a4p_good(r+i-1)||r[i].minute-r[i-1].minute!=1)continue;double pred[4];assert(a4p_var_predict(&v,r[i-1].r,1,pred));for(int j=0;j<4;j++){double d=r[i].r[j]-pred[j],z=r[i].r[j]-v.mean[j];err+=d*d;base+=z*z;}n++;}assert(n>1100&&err<base);
 double pred[4];assert(a4p_var_predict(&v,x,60,pred));v.b[0][1]=2;assert(!a4p_var_predict(&v,x,1,pred));r[10].minute=r[9].minute;assert(!a4p_pca_fit(r,3600,&q));
 printf("VAR training pairs=%zu holdout=%zu mse=%.6f baseline=%.6f\n",k.count,n,err/(4*n),base/(4*n));printf("PCA variance explained first two=%.6f same-side variance=%.6f offsetting variance=%.6f\n",(p.lambda[0]+p.lambda[1])/4,risk,hedge);puts("portfolio checks PASS");return 0;
}
