#ifndef A4_PORTFOLIO_H
#define A4_PORTFOLIO_H
#include <math.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>
#define A4P_N 4
/* Fixed order: XAUUSD, XAGUSD, EURUSD, GBPUSD. Returns in log bps.
 * Rows are synchronized completed bars at a fixed cadence, not price levels. */
typedef struct {uint64_t minute;double r[4];} a4p_row;
typedef struct {double mean[4],sd[4],cov[4][4],lambda[4],vec[4][4];size_t count;} a4p_pca;
typedef struct {double mean[4],sd[4],b[4][5],norm;size_t count;unsigned cadence;} a4p_var;
static inline int a4p_good(const a4p_row *r){for(int j=0;j<4;j++)if(!isfinite(r->r[j]))return 0;return 1;}
static inline int a4p_moments(const a4p_row *r,size_t n,double mean[4],double cov[4][4],double sd[4],size_t *count){
 if(!r||n<60)return 0;
 size_t k=0;double m[4]={0},c[4][4]={{0}};
 for(size_t i=0;i<n;i++){
  if(!r[i].minute||(i&&r[i].minute<=r[i-1].minute))return 0;
  if(!a4p_good(r+i))continue;
  k++;double d[4];for(int j=0;j<4;j++){d[j]=r[i].r[j]-m[j];m[j]+=d[j]/k;}
  for(int j=0;j<4;j++)for(int l=0;l<=j;l++)c[j][l]+=d[j]*(r[i].r[l]-m[l]);
 }
 if(k<60)return 0;
 for(int j=0;j<4;j++)for(int l=0;l<=j;l++){double v=c[j][l]/(k-1);if(!isfinite(v))return 0;cov[j][l]=cov[l][j]=v;}
 for(int j=0;j<4;j++){if(!isfinite(m[j])||cov[j][j]<=1e-16)return 0;mean[j]=m[j];sd[j]=sqrt(cov[j][j]);}
 *count=k;return 1;
}
/* Correlation PCA, Jacobi rotations; eigenvectors are columns. */
static inline int a4p_pca_fit(const a4p_row *r,size_t n,a4p_pca *out){
 if(!out)return 0;
 a4p_pca m={0};if(!a4p_moments(r,n,m.mean,m.cov,m.sd,&m.count))return 0;
 double a[4][4];for(int i=0;i<4;i++){m.vec[i][i]=1;for(int j=0;j<4;j++)a[i][j]=m.cov[i][j]/m.sd[i]/m.sd[j];}
 int converged=0;
 for(int it=0;it<100;it++){
  int p=0,q=1;double mx=0;for(int i=0;i<4;i++)for(int j=i+1;j<4;j++)if(fabs(a[i][j])>mx){mx=fabs(a[i][j]);p=i;q=j;}
  if(mx<1e-12){converged=1;break;}
  double th=.5*atan2(2*a[p][q],a[q][q]-a[p][p]),c=cos(th),s=sin(th),pp=a[p][p],qq=a[q][q],pq=a[p][q];
  for(int k=0;k<4;k++)if(k!=p&&k!=q){double u=a[k][p],v=a[k][q];a[k][p]=a[p][k]=c*u-s*v;a[k][q]=a[q][k]=s*u+c*v;}
  a[p][p]=c*c*pp-2*c*s*pq+s*s*qq;a[q][q]=s*s*pp+2*c*s*pq+c*c*qq;a[p][q]=a[q][p]=0;
  for(int k=0;k<4;k++){double u=m.vec[k][p],v=m.vec[k][q];m.vec[k][p]=c*u-s*v;m.vec[k][q]=s*u+c*v;}
 }
 if(!converged)return 0;
 for(int i=0;i<4;i++){if(a[i][i]<-1e-9||!isfinite(a[i][i]))return 0;m.lambda[i]=fmax(0,a[i][i]);}
 for(int i=0;i<4;i++)for(int j=i+1;j<4;j++)if(m.lambda[j]>m.lambda[i]){double z=m.lambda[i];m.lambda[i]=m.lambda[j];m.lambda[j]=z;for(int k=0;k<4;k++){z=m.vec[k][i];m.vec[k][i]=m.vec[k][j];m.vec[k][j]=z;}}
 for(int i=0;i<4;i++){int j=0;for(int k=1;k<4;k++)if(fabs(m.vec[k][i])>fabs(m.vec[j][i]))j=k;if(m.vec[j][i]<0)for(int k=0;k<4;k++)m.vec[k][i]=-m.vec[k][i];}
 *out=m;return 1;
}
/* Signed USD notionals / equity (dimensionless); output return variance in bps^2.
 * Not margin, expected P&L or an allocation recommendation. */
static inline int a4p_risk(const a4p_pca *m,const double w[4],double *variance,double factors[4]){
 if(!m||!w||!variance||!factors||m->count<60)return 0;
 double f[4]={0},v=0;for(int i=0;i<4;i++)if(!isfinite(w[i])||!isfinite(m->sd[i])||m->sd[i]<=0)return 0;
 for(int j=0;j<4;j++){if(!isfinite(m->lambda[j])||m->lambda[j]<0)return 0;for(int i=0;i<4;i++)f[j]+=w[i]*m->sd[i]*m->vec[i][j];v+=m->lambda[j]*f[j]*f[j];}
 if(!isfinite(v)||v<0)return 0;
 *variance=v;memcpy(factors,f,sizeof f);return 1;
}
static inline int a4p_solve(double a[5][9],double b[4][5]){
 for(int k=0;k<5;k++){int p=k;for(int i=k+1;i<5;i++)if(fabs(a[i][k])>fabs(a[p][k]))p=i;if(!isfinite(a[p][k])||fabs(a[p][k])<1e-12)return 0;
  for(int j=k;j<9;j++){double z=a[k][j];a[k][j]=a[p][j];a[p][j]=z;}double d=a[k][k];for(int j=k;j<9;j++)a[k][j]/=d;
  for(int i=0;i<5;i++)if(i!=k){d=a[i][k];for(int j=k;j<9;j++)a[i][j]-=d*a[k][j];}}
 for(int i=0;i<4;i++)for(int j=0;j<5;j++){b[i][j]=a[j][i+5];if(!isfinite(b[i][j]))return 0;}
 return 1;
}
/* Ridge VAR(1) fit. Gaps and incomplete rows cannot create a lag pair.
 * Infinity norm <1 is a sufficient (not necessary) stability condition. */
static inline int a4p_var_fit(const a4p_row *r,size_t n,unsigned cadence,double ridge,a4p_var *out){
 if(!out||!cadence||cadence>60||!isfinite(ridge)||ridge<=0)return 0;
 a4p_var m={0};double cov[4][4];size_t count;if(!a4p_moments(r,n,m.mean,cov,m.sd,&count))return 0;m.cadence=cadence;
 double a[5][9]={{0}};for(size_t i=1;i<n;i++){
  if(r[i].minute-r[i-1].minute!=cadence||!a4p_good(r+i)||!a4p_good(r+i-1))continue;
  double x[5]={1},y[4];for(int j=0;j<4;j++){x[j+1]=(r[i-1].r[j]-m.mean[j])/m.sd[j];y[j]=(r[i].r[j]-m.mean[j])/m.sd[j];}
  for(int j=0;j<5;j++){for(int k=0;k<5;k++)a[j][k]+=x[j]*x[k];for(int k=0;k<4;k++)a[j][k+5]+=x[j]*y[k];}m.count++;
 }
 if(m.count<60)return 0;
 for(int j=1;j<5;j++)a[j][j]+=ridge*m.count;
 if(!a4p_solve(a,m.b))return 0;
 for(int i=0;i<4;i++){double s=0;for(int j=1;j<5;j++)s+=fabs(m.b[i][j]);m.norm=fmax(m.norm,s);}if(m.norm>=1)return 0;
 *out=m;return 1;
}
/* Forecast cumulative log bps over h synchronized observations. */
static inline int a4p_var_predict(const a4p_var *m,const double last[4],unsigned h,double out[4]){
 if(!m||!last||!out||m->count<60||!h||h>60)return 0;
 double x[4],sum[4]={0};for(int i=0;i<4;i++){if(!isfinite(last[i])||!isfinite(m->mean[i])||!isfinite(m->sd[i])||m->sd[i]<=0||!isfinite(m->b[i][0]))return 0;double norm=0;for(int j=1;j<5;j++){if(!isfinite(m->b[i][j]))return 0;norm+=fabs(m->b[i][j]);}if(norm>=1)return 0;x[i]=(last[i]-m->mean[i])/m->sd[i];}
 for(unsigned k=0;k<h;k++){double y[4];for(int i=0;i<4;i++){y[i]=m->b[i][0];for(int j=0;j<4;j++)y[i]+=m->b[i][j+1]*x[j];sum[i]+=m->mean[i]+m->sd[i]*y[i];if(!isfinite(sum[i]))return 0;}memcpy(x,y,sizeof x);}
 memcpy(out,sum,sizeof sum);return 1;
}
#endif
