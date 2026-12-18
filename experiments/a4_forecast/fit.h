#ifndef A4_FIT_H
#define A4_FIT_H
#include "forecast.h"
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
/* Offline only. r[i] is a completed M1 return; NAN marks a gap/reset.
 * Origins use [i-60,i), outcomes use [i,i+h). end is exclusive. */
typedef struct {double low,high;} a4_cut;
typedef struct {double b[5],omega,alpha,beta,variance,floor; unsigned horizon; size_t count;} a4_fit;
typedef struct {double persistence,har,garch,blend;} a4_scores;
static inline int a4_rv(const double *r,size_t n,double *v){
    if(!n)return 0; double s=0; for(size_t j=0;j<n;j++){if(!isfinite(r[j]))return 0;s+=r[j]*r[j];}
    *v=s/n;return isfinite(*v);
}
static inline int a4_origin(const double *r,size_t i,unsigned h,double f,double x[5],double *y,double *rv){
    const unsigned k[4]={5,15,30,60}; double v;
    x[0]=1;for(int j=0;j<4;j++){if(!a4_rv(r+i-k[j],k[j],&v))return 0;x[j+1]=log(fmax(v,f));}
    *rv=v;if(!a4_rv(r+i,h,&v))return 0;*y=fmax(v,f);return 1;
}
static inline int a4_cmp(const void *a,const void *b){double x=*(const double*)a,y=*(const double*)b;return (x>y)-(x<y);}
static inline int a4_thresholds(const double *r,size_t end,a4_cut *out){
    if(!r||!out||end<120||end>SIZE_MAX/sizeof(double))return 0;
    double *v=malloc(end*sizeof(double));if(!v)return 0;size_t n=0;
    for(size_t i=60;i<=end;i++){double z;if(a4_rv(r+i-60,60,&z))v[n++]=z;}
    if(n<60){free(v);return 0;}qsort(v,n,sizeof(double),a4_cmp);
    a4_cut c={v[n/3],v[2*(n/3)]};free(v);if(!(c.high>c.low))return 0;*out=c;return 1;
}
static inline int a4_regime(double v,a4_cut c){return v<=c.low?0:v<=c.high?1:2;}
static inline int a4_solve(double a[5][6],double b[5]){
    for(int k=0;k<5;k++){int p=k;for(int j=k+1;j<5;j++)if(fabs(a[j][k])>fabs(a[p][k]))p=j;
        if(!isfinite(a[p][k])||fabs(a[p][k])<1e-14)return 0;
        for(int j=k;j<6;j++){double q=a[k][j];a[k][j]=a[p][j];a[p][j]=q;}
        double d=a[k][k];for(int j=k;j<6;j++)a[k][j]/=d;
        for(int i=0;i<5;i++)if(i!=k){d=a[i][k];for(int j=k;j<6;j++)a[i][j]-=d*a[k][j];}
    }for(int i=0;i<5;i++){b[i]=a[i][5];if(!isfinite(b[i]))return 0;}return 1;
}
static inline double a4_qlike(double y,double p){double z=y/p;return z-log(z)-1;}
/* Compute all four forecasts on identical chronological origins. No fitting here. */
static inline int a4_evaluate(const double *r,size_t begin,size_t end,a4_cut cut,int regime,const a4_fit *m,
                              a4_scores scale,a4_scores *loss,a4_scores *ratios,size_t *count){
    unsigned h=m->horizon;if(!h||end<60+h||begin>=end||regime< -1||regime>2)return 0;
    double state=m->variance;double ls[4]={0},rs[4]={0};size_t n=0,first=begin>60?begin:60;
    const double sc[4]={scale.persistence,scale.har,scale.garch,scale.blend};
    for(size_t i=0;i<end;i++){
        double next,g;if(!isfinite(r[i])){state=m->variance;continue;}
        if(!a4_garch(state,r[i],m->omega,m->alpha,m->beta,h,&next,&g))return 0;state=next;
        size_t o=i+1;if(o<first||o>end-h||(o-first)%h)continue;
        double x[5],y,v,har;if(!a4_origin(r,o,h,m->floor,x,&y,&v)||(regime>=0&&a4_regime(v,cut)!=regime))continue;
        if(!a4_har(r+o-60,m->b,m->floor,&har))return 0;
        double p[4]={exp(x[3]),har,g,sqrt(har)*sqrt(g)};
        for(int j=0;j<4;j++){if(!a4_pos(p[j])||!a4_pos(sc[j]))return 0;rs[j]+=y/p[j];ls[j]+=a4_qlike(y,p[j]*sc[j]);}n++;
    }
    if(!n)return 0;for(int j=0;j<4;j++){ls[j]/=n;rs[j]/=n;if(!isfinite(ls[j])||!a4_pos(rs[j]))return 0;}
    *loss=(a4_scores){ls[0],ls[1],ls[2],ls[3]};*ratios=(a4_scores){rs[0],rs[1],rs[2],rs[3]};*count=n;return 1;
}
/* Fit only [0,end). -1 = pooled; 0/1/2 = frozen training-defined regime.
 * GARCH grid uses horizon-specific QLIKE, not a maximum-likelihood claim. */
static inline int a4_fit_models(const double *r,size_t end,unsigned h,a4_cut cut,int regime,double floor,double ridge,a4_fit *out){
    if(!r||!out||!a4_pos(floor)||!a4_pos(ridge)||!h||h>60||end<60+h||regime< -1||regime>2)return 0;
    double a[5][6]={{0}},sum=0;size_t n=0,nv=0;for(size_t i=0;i<end;i++)if(isfinite(r[i])){sum+=r[i]*r[i];nv++;}
    if(!nv||!isfinite(sum))return 0;a4_fit m={0};m.variance=fmax(sum/nv,floor);m.floor=floor;m.horizon=h;
    for(size_t i=60;i<=end-h;i+=h){double x[5],y,v;if(!a4_origin(r,i,h,floor,x,&y,&v)||(regime>=0&&a4_regime(v,cut)!=regime))continue;
        for(int j=0;j<5;j++){for(int k=0;k<5;k++)a[j][k]+=x[j]*x[k];a[j][5]+=x[j]*log(y);}n++;}
    if(n<30)return 0;for(int j=1;j<5;j++)a[j][j]+=ridge*n;if(!a4_solve(a,m.b))return 0;m.count=n;
    const double al[]={.025,.05,.1,.15,.2},be[]={.6,.75,.85,.9,.94,.97};double best=INFINITY;
    a4_scores ones={1,1,1,1},loss,ratio;size_t count;
    for(size_t i=0;i<sizeof al/sizeof *al;i++)for(size_t j=0;j<sizeof be/sizeof *be;j++){
        double p=al[i]+be[j];if(p>=.995)continue;m.alpha=al[i];m.beta=be[j];m.omega=(1-p)*m.variance;
        if(a4_evaluate(r,0,end,cut,regime,&m,ones,&loss,&ratio,&count)&&loss.garch<best){best=loss.garch;*out=m;}}
    return isfinite(best);
}
#endif
