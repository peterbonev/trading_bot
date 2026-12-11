#ifndef A4_ASYMMETRIC_H
#define A4_ASYMMETRIC_H
#include <math.h>
#include <stddef.h>
/* All variances and returns use consistent units. Zero-mean innovations.
 * Multi-step expectations assume independent standard Gaussian innovations.
 * Caller owns non-null outputs; failure leaves outputs unchanged. */
#define A4_ABS_NORMAL_MEAN 0.79788456080286535588
#define A4_INV_SQRT2 0.70710678118654752440
static inline int a4_asym_pos(double x){return isfinite(x)&&x>0;}
static inline int a4_gjr(double prev,double ret,double omega,double alpha,double beta,double gamma,unsigned h,double *next,double *avg){
    double rho=alpha+beta+gamma*.5;
    if(!a4_asym_pos(prev)||!isfinite(ret)||!a4_asym_pos(omega)||!isfinite(alpha)||!isfinite(beta)||!isfinite(gamma)||alpha<0||beta<0||alpha+gamma<0||rho<0||rho>=1||!h||h>1440)return 0;
    double first=omega+(alpha+(ret<0?gamma:0))*ret*ret+beta*prev;
    double v=first,s=0;
    for(unsigned i=0;i<h;i++){if(!a4_asym_pos(v))return 0;s+=v;v=omega+rho*v;}
    if(!a4_asym_pos(s))return 0;
    *next=first;*avg=s/h;return 1;
}
/* log E exp(c (|Z|-E|Z|)+d Z), Z~N(0,1). */
static inline double a4_eg_mgf(double c,double d){
    double p=c+d,m=c-d;
    return log(exp(.5*p*p)*.5*erfc(-p*A4_INV_SQRT2)+exp(.5*m*m)*.5*erfc(-m*A4_INV_SQRT2))-c*A4_ABS_NORMAL_MEAN;
}
/* EGARCH parameterization uses unconditional mean log variance mu.
 * Expected variance, not exp(expected log variance), for the horizon. */
static inline int a4_egarch(double prev,double ret,double mu,double alpha,double beta,double gamma,unsigned h,double *next,double *avg){
    if(!a4_asym_pos(prev)||!isfinite(ret)||!isfinite(mu)||!isfinite(alpha)||!isfinite(beta)||!isfinite(gamma)||alpha<0||alpha>1||beta<0||beta>=1||fabs(gamma)>1||!h||h>1440)return 0;
    double z=ret/sqrt(prev),l=mu+beta*(log(prev)-mu)+alpha*(fabs(z)-A4_ABS_NORMAL_MEAN)+gamma*z;
    double first=exp(l),s=0,power=1,correction=0;
    for(unsigned i=0;i<h;i++){
        double v=exp(mu+power*(l-mu)+correction);
        if(!a4_asym_pos(v))return 0;
        s+=v;correction+=a4_eg_mgf(power*alpha,power*gamma);power*=beta;
    }
    if(!a4_asym_pos(first)||!a4_asym_pos(s))return 0;
    *next=first;*avg=s/h;return 1;
}
#endif
