#include "dse17.h"
#include <math.h>
#include <string.h>
static int flag(size_t i){return i>=2232u&&i<2562u;}
int dse17_normalize(const float *raw,size_t n,const float *mu,const float *sd,size_t nn,double *out,size_t cap){
 if(!out||cap!=DSE8_INPUT)return 0;
 memset(out,0,cap*sizeof(*out));
 if(!raw||!mu||!sd||n!=DSE8_INPUT||nn!=DSE8_INPUT)return 0;
 for(size_t i=0;i<n;++i){
  if(!isfinite(raw[i])||!isfinite(mu[i])||!isfinite(sd[i])||sd[i]<=0)goto bad;
  if(flag(i)){
   if(raw[i]!=0.f&&raw[i]!=1.f)goto bad;
   out[i]=(double)raw[i];
  }else{
   /* The explicit float intermediate matches the frozen NumPy ABI. */
   float delta=raw[i]-mu[i];float v=delta/sd[i];
   if(!isfinite(v))goto bad;
   out[i]=(double)fmaxf(-8.f,fminf(8.f,v));
  }
 }
 return 1;
 bad:memset(out,0,cap*sizeof(*out));return 0;
}
dse16_reason dse17_raw_evaluate(const double *bank,size_t count,const float *raw,size_t n,const float *mu,const float *sd,size_t nn,const double *t,size_t nt,unsigned side,double floor){
 double x[DSE8_INPUT];
 if(!dse17_normalize(raw,n,mu,sd,nn,x,DSE8_INPUT))return DSE16_INVALID;
 for(size_t i=2232u;i<2562u;++i)if(x[i]!=1.)return DSE16_INVALID;
 return dse16_bank_evaluate(bank,count,x,DSE8_INPUT,t,nt,side,floor);
}
permit dse17_raw_prepare(const guard *g,intent action,bool valid,const double *bank,size_t count,const float *raw,size_t n,const float *mu,const float *sd,size_t nn,const double *t,size_t nt,unsigned side,double floor){
 if(!g)return (permit){0};
 return guard_prepare(g,action,valid&&dse17_raw_evaluate(bank,count,raw,n,mu,sd,nn,t,nt,side,floor)==DSE16_CLEAR);
}
