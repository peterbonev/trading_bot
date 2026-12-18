#ifndef A4_ASYMMETRIC_FIT_H
#define A4_ASYMMETRIC_FIT_H
#include "asymmetric.h"
/* Offline fitting, returns in chronological order, NAN denotes discontinuity.
 * Model 0 symmetric GARCH, 1 signed GJR, 2 signed EGARCH. */
typedef struct {int kind; unsigned h; double alpha,beta,gamma,variance,anchor,floor;} a4_asym_model;
typedef struct {double low,high;} a4_asym_cut;
static inline int a4_asym_step(a4_asym_model m,double prev,double r,unsigned h,double *next,double *avg){
    if(m.kind==2)return a4_egarch(prev,r,m.anchor,m.alpha,m.beta,m.gamma,h,next,avg);
    if(m.kind==0||m.kind==1)return a4_gjr(prev,r,m.anchor,m.alpha,m.beta,m.gamma,h,next,avg);
    return 0;
}
static inline int a4_asym_rv(const double *r,size_t n,double *v){
    double s=0;if(!n)return 0;for(size_t i=0;i<n;i++){if(!isfinite(r[i]))return 0;s+=r[i]*r[i];}*v=s/n;return isfinite(*v);
}
/* begin/end are exclusive-fold bounds: no target after end, no fit here.
 * Regime uses only trailing 60 returns, frozen thresholds from training. */
static inline int a4_asym_eval(const double *r,size_t begin,size_t end,a4_asym_cut c,int regime,a4_asym_model m,double scale,double *loss,double *ratio,size_t *count){
    if(!r||!a4_asym_pos(scale)||!a4_asym_pos(m.variance)||!a4_asym_pos(m.floor)||!m.h||m.h>60||end<60+m.h||begin>=end||regime< -1||regime>2|| (regime>=0&&(!isfinite(c.low)||!isfinite(c.high)||c.low<0||c.high<=c.low)))return 0;
    double state=m.variance,s=0,q=0;size_t n=0,first=begin>60?begin:60;
    for(size_t i=0;i<end;i++){
        if(!isfinite(r[i])){state=m.variance;continue;}
        double next,p;size_t o=i+1;int origin=o>=first&&o<=end-m.h&&(o-first)%m.h==0;
        if(!a4_asym_step(m,state,r[i],origin?m.h:1,&next,&p))return 0;
        state=next;if(!origin)continue;
        double v,y;if(!a4_asym_rv(r+o-60,60,&v)||!a4_asym_rv(r+o,m.h,&y))continue;
        int g=v<=c.low?0:v<=c.high?1:2;if(regime>=0&&g!=regime)continue;
        y=fmax(y,m.floor);p=fmax(p,m.floor);double z=y/(p*scale);
        if(!a4_asym_pos(z))return 0;
        s+=z-log(z)-1;q+=y/p;n++;
    }
    if(!n||!isfinite(s)||!a4_asym_pos(q))return 0;
    *loss=s/n;*ratio=q/n;*count=n;return 1;
}
/* Grid selected by training QLIKE only. Same origin rule for every model.
 * Variance targeting is a restricted parameterization, not full MLE. */
static inline int a4_asym_fit(const double *r,size_t end,unsigned h,a4_asym_cut c,int regime,int kind,double floor,a4_asym_model *out){
    if(!r||!out||kind<0||kind>2||!h||h>60||end<60+h||!a4_asym_pos(floor))return 0;
    double v=0;size_t n=0;for(size_t i=0;i<end;i++)if(isfinite(r[i])){v+=r[i]*r[i];n++;}
    if(!n||!isfinite(v))return 0;
    v=fmax(v/n,floor);const double aa[]={.025,.05,.1,.2},bb[]={.6,.8,.9,.95},gg[]={-.2,-.1,-.05,0,.05,.1,.2};
    double best=INFINITY; a4_asym_model winner={0};
    for(size_t i=0;i<4;i++)for(size_t j=0;j<4;j++)for(size_t k=0;k<7;k++){
        double a=aa[i],b=bb[j],g=gg[k];if(kind==0&&g!=0)continue;
        double rho=a+b+.5*g;if(kind!=2&&(a+g<0||rho>=.995))continue;
        a4_asym_model m={kind,h,a,b,g,v,kind==2?log(v):(1-rho)*v,floor};double loss,ratio;size_t count;
        if(a4_asym_eval(r,0,end,c,regime,m,1,&loss,&ratio,&count)&&count>=30&&loss<best){best=loss;winner=m;}
    }
    if(!isfinite(best))return 0;
    *out=winner;return 1;
}
#endif
