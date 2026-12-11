#ifndef A4_QUANTILE_H
#define A4_QUANTILE_H
#include <math.h>
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#define A4Q_MAX 32
#define A4Q_N 3
static const double a4q_tau[3]={.05,.5,.95};
typedef struct {size_t d;int excursion;double mean[A4Q_MAX],scale[A4Q_MAX],w[A4Q_MAX],b[3];} a4q_model;
typedef struct {double value,weight;} a4q_pair;
static inline int a4q_cmp(const void *a,const void *b){double x=((const a4q_pair*)a)->value,y=((const a4q_pair*)b)->value;return (x>y)-(x<y);}
static inline double a4q_order(a4q_pair *a,size_t n,double tau){
 qsort(a,n,sizeof *a,a4q_cmp);double sum=0,c=0;for(size_t i=0;i<n;i++)sum+=a[i].weight;
 for(size_t i=0;i<n;i++){c+=a[i].weight;if(c>=tau*sum)return a[i].value;}return a[n-1].value;
}
/* Parallel conditional quantiles: LAD shared slope and empirical residual offsets.
 * Training-only allocation. x is row-major, y contains terminal signed return
 * or nonnegative excursion, in bps. n is the caller's frozen training prefix. */
static inline int a4q_fit(const double *x,const double *y,size_t n,size_t d,int excursion,unsigned sweeps,a4q_model *out){
 if(!x||!y||!out||d<1||d>A4Q_MAX||n<60||n<=d||n>SIZE_MAX/sizeof(a4q_pair)||n>SIZE_MAX/d/sizeof(double)||!sweeps||sweeps>200||(excursion!=0&&excursion!=1))return 0;
 a4q_pair *a=malloc(n*sizeof *a);double *z=malloc(n*d*sizeof *z),*res=malloc(n*sizeof *res);int ok=0;a4q_model m={0};m.d=d;m.excursion=excursion;
 if(!a||!z||!res)goto done;
 for(size_t j=0;j<d;j++){double mean=0,m2=0;for(size_t i=0;i<n;i++){double v=x[i*d+j];if(!isfinite(v))goto done;double delta=v-mean;mean+=delta/(i+1);m2+=delta*(v-mean);}if(!isfinite(mean)||!isfinite(m2)||m2<0)goto done;m.mean[j]=mean;m.scale[j]=sqrt(m2/n);if(m.scale[j]<1e-12)m.scale[j]=1;for(size_t i=0;i<n;i++){z[i*d+j]=(x[i*d+j]-mean)/m.scale[j];if(!isfinite(z[i*d+j]))goto done;}}
 for(size_t i=0;i<n;i++){if(!isfinite(y[i])||(excursion&&y[i]<0))goto done;res[i]=excursion?log1p(y[i]):y[i];}
 double intercept=0;
 for(unsigned it=0;it<sweeps;it++){
  for(size_t i=0;i<n;i++){a[i]=(a4q_pair){res[i]+intercept,1};if(!isfinite(a[i].value))goto done;}double b=a4q_order(a,n,.5);
  for(size_t i=0;i<n;i++)res[i]-=b-intercept;
  intercept=b;
  for(size_t j=0;j<d;j++){size_t k=0;for(size_t i=0;i<n;i++){double v=z[i*d+j];if(fabs(v)<1e-12)continue;double t=res[i]/v+m.w[j];if(!isfinite(t))goto done;a[k++]=(a4q_pair){t,fabs(v)};}if(!k)continue;double w=a4q_order(a,k,.5);for(size_t i=0;i<n;i++){res[i]-=(w-m.w[j])*z[i*d+j];if(!isfinite(res[i]))goto done;}m.w[j]=w;}
 }
 for(int q=0;q<3;q++){for(size_t i=0;i<n;i++){a[i]=(a4q_pair){res[i]+intercept,1};if(!isfinite(a[i].value))goto done;}m.b[q]=a4q_order(a,n,a4q_tau[q]);}
 *out=m;ok=1;
 done:free(a);free(z);free(res);return ok;
}
/* Allocation-free, monotonic by construction. Excursions back-transform to
 * nonnegative bps; truncation at zero creates a permitted atom at zero. */
static inline int a4q_predict(const a4q_model *m,const double *x,double out[3]){
 if(!m||!x||!out||!m->d||m->d>A4Q_MAX||(m->excursion!=0&&m->excursion!=1)||m->b[0]>m->b[1]||m->b[1]>m->b[2])return 0;
 double v=0,p[3];for(size_t j=0;j<m->d;j++){if(!isfinite(x[j])||!isfinite(m->mean[j])||!isfinite(m->scale[j])||m->scale[j]<=0||!isfinite(m->w[j]))return 0;v+=m->w[j]*(x[j]-m->mean[j])/m->scale[j];}
 for(int j=0;j<3;j++){double t=v+m->b[j];if(!isfinite(t))return 0;p[j]=m->excursion?expm1(fmax(0,t)):t;if(!isfinite(p[j]))return 0;}
 memcpy(out,p,sizeof p);return 1;
}
typedef struct {uint64_t minute;double open,high,low,close;} a4q_bar;
typedef struct {double terminal,mfe,mae;} a4q_target;
/* Entry = first future bar open; each row is a completed M1 bar with close
 * timestamp. Caller aligns features to preceding close; no future feature use.
 * No spread/slippage or intrabar ordering claims. MFE/MAE both nonnegative. */
static inline int a4q_targets(const a4q_bar *b,size_t n,size_t origin,unsigned h,int side,a4q_target *out){
 if(!b||!out||origin==0||origin>=n||!h||h>60||h>n-origin||(side!=1&&side!=-1))return 0;
 double entry=b[origin].open;if(!isfinite(entry)||entry<=0)return 0;double hi=entry,lo=entry;
 for(size_t j=origin;j<origin+h;j++){a4q_bar v=b[j];if(v.minute<=b[j-1].minute||v.minute-b[j-1].minute!=1||!isfinite(v.open)||!isfinite(v.high)||!isfinite(v.low)||!isfinite(v.close)||v.low<=0||v.low>fmin(v.open,v.close)||v.high<fmax(v.open,v.close))return 0;hi=fmax(hi,v.high);lo=fmin(lo,v.low);}
 double up=10000*(log(hi)-log(entry)),down=10000*(log(entry)-log(lo)),term=side*10000*(log(b[origin+h-1].close)-log(entry));
 if(!isfinite(up)||!isfinite(down)||!isfinite(term))return 0;
 *out=(a4q_target){term,side==1?up:down,side==1?down:up};return 1;
}
typedef struct {double pinball[3],below[3],at_or_below[3],interval;size_t n;} a4q_metrics;
static inline int a4q_score(const a4q_model *m,const double *x,const double *y,size_t n,a4q_metrics *out){
 if(!m||!x||!y||!out||!n||!m->d||m->d>A4Q_MAX||n>SIZE_MAX/m->d/sizeof(double))return 0;
 a4q_metrics s={0};for(size_t i=0;i<n;i++){double p[3];if(!isfinite(y[i])||(m->excursion&&y[i]<0)||!a4q_predict(m,x+i*m->d,p))return 0;for(int j=0;j<3;j++){double e=y[i]-p[j];s.pinball[j]+=e>=0?a4q_tau[j]*e:(a4q_tau[j]-1)*e;s.below[j]+=y[i]<p[j];s.at_or_below[j]+=y[i]<=p[j];}s.interval+=y[i]>=p[0]&&y[i]<=p[2];}
 for(int j=0;j<3;j++){s.pinball[j]/=n;s.below[j]/=n;s.at_or_below[j]/=n;if(!isfinite(s.pinball[j]))return 0;}s.interval/=n;s.n=n;*out=s;return 1;
}
#endif
