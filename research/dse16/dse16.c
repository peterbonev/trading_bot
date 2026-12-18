#include "dse16.h"
#include <math.h>
static double sigmoid(double x){
 if(x>=60)return 1.0;
 if(x<=-60)return 0.0;
 return 1.0/(1.0+exp(-x));
}
dse16_reason dse16_evaluate(const double *o,size_t n,const double *t,size_t nt,unsigned side,double floor){
 if(!o||!t||n!=DSE16_EXPERTS*DSE16_HEADS||nt!=DSE16_EXPERTS||side>1||!isfinite(floor))return DSE16_INVALID;
 for(size_t i=0;i<n;++i)if(!isfinite(o[i]))return DSE16_INVALID;
 for(size_t i=0;i<nt;++i)if(!isfinite(t[i])||t[i]<0||t[i]>1.00001)return DSE16_INVALID;
 double e[DSE16_EXPERTS];
 for(size_t i=0;i<nt;++i){
  const double *v=o+i*DSE16_HEADS;
  double p=(sigmoid(v[0])+sigmoid(v[4])+sigmoid(v[8])+sigmoid(v[12]))*.25;
  if(p>=t[i])return DSE16_DISASTER;
  e[i]=v[13+side];
 }
 for(size_t i=1;i<nt;++i){double x=e[i];size_t j=i;while(j&&e[j-1]>x){e[j]=e[j-1];--j;}e[j]=x;}
 double mid=e[4]*.5+e[5]*.5;
 return mid>=floor?DSE16_CLEAR:DSE16_ECONOMIC;
}
permit dse16_prepare(const guard *g,intent action,bool valid,const double *o,size_t n,const double *t,size_t nt,unsigned side,double floor){
 if(!g)return (permit){0};
 return guard_prepare(g,action,valid&&dse16_evaluate(o,n,t,nt,side,floor)==DSE16_CLEAR);
}
#include "symmetric.h"
dse16_reason dse16_bank_evaluate(const double *bank,size_t count,const double *x,size_t nx,const double *t,size_t nt,unsigned side,double floor){
 if(!bank||count!=DSE16_EXPERTS*DSE8_WEIGHTS||!x||nx!=DSE8_INPUT)return DSE16_INVALID;
 double out[DSE16_EXPERTS*DSE16_HEADS];
 for(size_t i=0;i<DSE16_EXPERTS;++i)if(!dse8_forward(bank+i*DSE8_WEIGHTS,DSE8_WEIGHTS,x,nx,out+i*DSE16_HEADS,DSE16_HEADS))return DSE16_INVALID;
 return dse16_evaluate(out,DSE16_EXPERTS*DSE16_HEADS,t,nt,side,floor);
}
permit dse16_bank_prepare(const guard *g,intent action,bool valid,const double *bank,size_t count,const double *x,size_t nx,const double *t,size_t nt,unsigned side,double floor){
 if(!g)return (permit){0};
 return guard_prepare(g,action,valid&&dse16_bank_evaluate(bank,count,x,nx,t,nt,side,floor)==DSE16_CLEAR);
}
