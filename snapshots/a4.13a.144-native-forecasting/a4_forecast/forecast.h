#ifndef A4_FORECAST_H
#define A4_FORECAST_H
#include <stddef.h>
#include <math.h>
#define A4_HMM_N 3
#define A4_Q_N 3
/* All return/variance units must match fitted parameters. Evidence only. */
static inline int a4_pos(double x){return isfinite(x)&&x>0;}
static inline int a4_prob(double x){return isfinite(x)&&x>=0&&x<=1;}
/* log HAR: intercept plus four coefficients for trailing mean squared returns. */
static inline int a4_har(const double r[60],const double b[5],double floor,double *out){
    const int k[4]={5,15,30,60}; double s=0,z=b[0];
    if(!a4_pos(floor)||!isfinite(z))return 0;
    for(int i=0;i<60;i++)if(!isfinite(r[i]))return 0;
    for(int j=0;j<4;j++){s=0;for(int i=60-k[j];i<60;i++)s+=r[i]*r[i];z+=b[j+1]*log(fmax(s/k[j],floor));}
    double v=exp(z);if(!a4_pos(v))return 0;*out=v;return 1;
}
/* GARCH(1,1): previous conditional variance and most recent observed return. */
static inline int a4_garch(double prev,double r,double omega,double a,double b,unsigned horizon,double *next,double *avg){
    if(!a4_pos(prev)||!isfinite(r)||!a4_pos(omega)||!a4_prob(a)||!a4_prob(b)||a+b>=1||!horizon||horizon>1440)return 0;
    double h=omega+a*r*r+b*prev,s=0,first=h;
    for(unsigned i=0;i<horizon;i++){s+=h;h=omega+(a+b)*h;}
    if(!a4_pos(first)||!a4_pos(s))return 0;*next=first;*avg=s/horizon;return 1;
}
/* HMM forward update: externally calibrated likelihoods, rows stochastic. */
static inline int a4_hmm(const double p[3],const double t[3][3],const double likelihood[3],double out[3]){
    double ps=0,z[3]={0},sum=0;for(int i=0;i<3;i++){if(!a4_prob(p[i])||!isfinite(likelihood[i])||likelihood[i]<0)return 0;ps+=p[i];double row=0;for(int j=0;j<3;j++){if(!a4_prob(t[i][j]))return 0;row+=t[i][j];z[j]+=p[i]*t[i][j];}if(fabs(row-1)>1e-8)return 0;}
    if(fabs(ps-1)>1e-8)return 0;for(int j=0;j<3;j++){z[j]*=likelihood[j];sum+=z[j];}if(!a4_pos(sum))return 0;for(int j=0;j<3;j++)out[j]=z[j]/sum;return 1;
}
/* Local-linear-trend Kalman filter: log price and velocity, Joseph covariance. */
typedef struct {double level,velocity,p00,p01,p11;} a4_kstate;
static inline int a4_kalman(a4_kstate *s,double y,double dt,double q,double r){
    if(!isfinite(y)||!a4_pos(dt)||!a4_pos(q)||!a4_pos(r)||!isfinite(s->level)||!isfinite(s->velocity)||!a4_pos(s->p00)||!a4_pos(s->p11)||!isfinite(s->p01)||s->p00*s->p11<s->p01*s->p01)return 0;
    double x=s->level+dt*s->velocity,v=s->velocity;
    double a=s->p00+2*dt*s->p01+dt*dt*s->p11+q*dt*dt*dt/3,b=s->p01+dt*s->p11+q*dt*dt/2,c=s->p11+q*dt;
    double d=a+r,k=a/d,l=b/d,e=y-x,u=1-k;
    a4_kstate n={x+k*e,v+l*e,u*u*a+k*k*r,u*(b-l*a)+k*l*r,c-2*l*b+l*l*a+l*l*r};
    if(!isfinite(n.level)||!isfinite(n.velocity)||!a4_pos(n.p00)||!a4_pos(n.p11)||!isfinite(n.p01)||n.p00*n.p11<n.p01*n.p01)return 0;*s=n;return 1;
}
/* Three fitted linear quantiles; reject crossing, never sort away a bad model. */
static inline int a4_quantiles(const double *x,size_t n,const double *b,double out[3]){
    if(!n||n>256)return 0;double z[3];for(int j=0;j<3;j++){z[j]=b[j*(n+1)];for(size_t i=0;i<n;i++)z[j]+=b[j*(n+1)+i+1]*x[i];if(!isfinite(z[j]))return 0;}if(z[0]>z[1]||z[1]>z[2])return 0;for(int j=0;j<3;j++)out[j]=z[j];return 1;
}
/* Explicit opt-in; disabled unless the model manifest and NN interface qualify. */
static inline int a4_evidence_allowed(int manifest_ok,int nn_ok,int market_data_ok){return manifest_ok==1&&nn_ok==1&&market_data_ok==1;}
#endif
