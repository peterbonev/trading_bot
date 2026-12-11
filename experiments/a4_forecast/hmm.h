#ifndef A4_HMM_CAL_H
#define A4_HMM_CAL_H
#include <math.h>
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#define A4H_N 3
#define A4H_MIN_VAR 1e-6
/* One observation = log mean squared returns at a fixed cadence. NAN = gap.
 * Fit only a chronological training prefix. State IDs ordered by emission mean. */
typedef struct {double pi[3],t[3][3],mu[3],var[3];} a4h_model;
typedef struct {double p[3];int ready;} a4h_filter;
static inline int a4h_dist(const double p[3]){
    double s=0;for(int j=0;j<3;j++){if(!isfinite(p[j])||p[j]<0||p[j]>1)return 0;s+=p[j];}return fabs(s-1)<1e-8;
}
static inline int a4h_valid(const a4h_model *m){
    if(!m||!a4h_dist(m->pi))return 0;
    for(int j=0;j<3;j++)if(!a4h_dist(m->t[j])||!isfinite(m->mu[j])||!isfinite(m->var[j])||m->var[j]<A4H_MIN_VAR||m->t[j][j]>=1||(j&&m->mu[j]<=m->mu[j-1]))return 0;
    return 1;
}
static inline int a4h_emission(const a4h_model *m,double x,double e[3],double *shift){
    double a[3],mx=-INFINITY;for(int j=0;j<3;j++){double d=x-m->mu[j];a[j]=-.5*(log(6.283185307179586*m->var[j])+d*d/m->var[j]);if(a[j]>mx)mx=a[j];}
    if(!isfinite(mx))return 0;
    for(int j=0;j<3;j++)e[j]=exp(a[j]-mx);
    *shift=mx;return 1;
}
static inline int a4h_normalize(double p[3],double *scale){
    double s=p[0]+p[1]+p[2];if(!isfinite(s)||s<=0)return 0;
    for(int j=0;j<3;j++)p[j]/=s;
    *scale=s;return 1;
}
static inline void a4h_predict(const a4h_model *m,const double p[3],double q[3]){
    for(int j=0;j<3;j++){q[j]=0;for(int k=0;k<3;k++)q[j]+=p[k]*m->t[k][j];}
}
/* Streaming causal filter. NAN explicitly resets; infinity is invalid. */
static inline int a4h_update(const a4h_model *m,a4h_filter *s,double x){
    if(!a4h_valid(m)||!s)return 0;
    if(isnan(x)){memset(s,0,sizeof *s);return 1;}
    if(!isfinite(x)||(s->ready&&!a4h_dist(s->p)))return 0;
    double p[3],e[3],shift,scale;if(!a4h_emission(m,x,e,&shift))return 0;
    if(s->ready)a4h_predict(m,s->p,p);else memcpy(p,m->pi,sizeof p);
    for(int j=0;j<3;j++)p[j]*=e[j];
    if(!a4h_normalize(p,&scale))return 0;
    memcpy(s->p,p,sizeof p);s->ready=1;return 1;
}
/* Future occupancy, first-hit HIGH within h steps, geometric mean duration
 * conditional on each current regime. HIGH at t does not count as a future hit. */
static inline int a4h_forecast(const a4h_model *m,const a4h_filter *s,unsigned h,double occupancy[3],double *hit,double duration[3]){
    if(!a4h_valid(m)||!s||!s->ready||!a4h_dist(s->p)||!h||h>1440)return 0;
    double p[3],q[3],survive[3],u[3];memcpy(p,s->p,sizeof p);memcpy(survive,p,sizeof p);
    for(unsigned i=0;i<h;i++){a4h_predict(m,p,q);memcpy(p,q,sizeof p);a4h_predict(m,survive,u);u[2]=0;memcpy(survive,u,sizeof u);}
    memcpy(occupancy,p,sizeof p);*hit=fmin(1,fmax(0,1-survive[0]-survive[1]));for(int j=0;j<3;j++)duration[j]=1/(1-m->t[j][j]);return 1;
}
/* Causal feature. Do not feed a window spanning a gap. */
static inline int a4h_logrv(const double *r,size_t n,double floor,double *x){
    if(!r||!n||!isfinite(floor)||floor<=0)return 0;
    double v=0;for(size_t i=0;i<n;i++){if(!isfinite(r[i]))return 0;v+=r[i]*r[i];}
    if(!isfinite(v))return 0;
    *x=log(fmax(v/n,floor));return 1;
}
static inline int a4h_cmp(const void *a,const void *b){double x=*(const double*)a,y=*(const double*)b;return (x>y)-(x<y);}
/* Offline scaled Baum-Welch; smoothing regularizer and variance floor.
 * No backward-smoothed posterior exposed to runtime or student feature API. */
typedef struct {double a[3],e[3],scale;} a4h_row;
static inline int a4h_fit(const double *x,size_t n,unsigned iterations,a4h_model *out){
    if(!x||!out||n<90||n>SIZE_MAX/sizeof(a4h_row)||!iterations||iterations>200)return 0;
    a4h_row *r=calloc(n,sizeof *r);double *sorted=malloc(n*sizeof *sorted);if(!r||!sorted){free(r);free(sorted);return 0;}
    int ok=0;size_t count=0;double sum=0,sq=0;
    for(size_t i=0;i<n;i++){if(isnan(x[i]))continue;if(!isfinite(x[i])||fabs(x[i])>1000)goto done;sorted[count++]=x[i];sum+=x[i];sq+=x[i]*x[i];}
    if(count<90)goto done;
    qsort(sorted,count,sizeof *sorted,a4h_cmp);
    double vv=fmax(sq/count-(sum/count)*(sum/count),A4H_MIN_VAR);a4h_model m={0};
    for(int j=0;j<3;j++){m.pi[j]=1./3;m.mu[j]=sorted[(size_t)(2*j+1)*count/6];m.var[j]=fmax(vv/4,A4H_MIN_VAR);for(int k=0;k<3;k++)m.t[j][k]=j==k?.9:.05;}
    if(!a4h_valid(&m))goto done;
    for(unsigned it=0;it<iterations;it++){
        double starts[3]={.001,.001,.001},trans[3][3],mass[3]={0},sx[3]={0},sxx[3]={0};
        for(int j=0;j<3;j++)for(int k=0;k<3;k++)trans[j][k]=.001;
        for(size_t i=0;i<n;i++){
            if(isnan(x[i]))continue;
            double shift;if(!a4h_emission(&m,x[i],r[i].e,&shift))goto done;
            if(!i||isnan(x[i-1]))memcpy(r[i].a,m.pi,sizeof m.pi);else a4h_predict(&m,r[i-1].a,r[i].a);
            for(int j=0;j<3;j++)r[i].a[j]*=r[i].e[j];
            if(!a4h_normalize(r[i].a,&r[i].scale))goto done;
        }
        double back[3]={1,1,1};
        for(size_t i=n;i-- >0;){
            if(isnan(x[i]))continue;
            if(i+1==n||isnan(x[i+1])){for(int j=0;j<3;j++)back[j]=1;}
            else {double b[3]={0},xi[3][3],z=0;for(int j=0;j<3;j++)for(int k=0;k<3;k++){double v=m.t[j][k]*r[i+1].e[k]*back[k];b[j]+=v;xi[j][k]=r[i].a[j]*v;z+=xi[j][k];}
                if(!isfinite(z)||z<=0)goto done;
                for(int j=0;j<3;j++){back[j]=b[j]/r[i+1].scale;for(int k=0;k<3;k++)trans[j][k]+=xi[j][k]/z;}}
            double g[3],s;for(int j=0;j<3;j++)g[j]=r[i].a[j]*back[j];if(!a4h_normalize(g,&s))goto done;
            for(int j=0;j<3;j++){mass[j]+=g[j];sx[j]+=g[j]*x[i];sxx[j]+=g[j]*x[i]*x[i];if(!i||isnan(x[i-1]))starts[j]+=g[j];}
        }
        double scale;if(!a4h_normalize(starts,&scale))goto done;
        for(int j=0;j<3;j++){if(mass[j]<10||!a4h_normalize(trans[j],&scale))goto done;m.mu[j]=sx[j]/mass[j];m.var[j]=fmax(sxx[j]/mass[j]-m.mu[j]*m.mu[j],A4H_MIN_VAR);}
        int order[3]={0,1,2};for(int j=0;j<3;j++)for(int k=j+1;k<3;k++)if(m.mu[order[k]]<m.mu[order[j]]){int t=order[j];order[j]=order[k];order[k]=t;}
        a4h_model next={0};for(int j=0;j<3;j++){int a=order[j];next.pi[j]=starts[a];next.mu[j]=m.mu[a];next.var[j]=m.var[a];for(int k=0;k<3;k++)next.t[j][k]=trans[a][order[k]];}
        if(!a4h_valid(&next))goto done;
        m=next;
    }
    *out=m;ok=1;
done:free(r);free(sorted);return ok;
}
#endif
