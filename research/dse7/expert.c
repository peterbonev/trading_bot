#include "expert.h"
#include <math.h>
#include <string.h>
size_t dse7_parameter_count(unsigned w){if(w!=64&&w!=96)return 0;size_t h=w/2;return 2*DSE7_FEATURES+w*DSE7_FEATURES+3*w+h*w+h+129*h+129;}
static double sigmoid(double z){return z>=0?1/(1+exp(-z)):exp(z)/(1+exp(z));}
static double silu(double z){return z*sigmoid(z);}
int dse7_predict(const float *p,size_t count,unsigned w,const float *x,size_t n,float *out,size_t cap){
 if(!out||cap!=DSE7_OUTPUTS)return 0;
 memset(out,0,cap*sizeof(*out));
 if(!p||!x||!dse7_parameter_count(w)||count!=dse7_parameter_count(w)||n!=DSE7_FEATURES)return 0;
 for(size_t i=0;i<count;i++)if(!isfinite(p[i]))return 0;
 double norm[DSE7_FEATURES],a[96],b[48];size_t h=w/2;
 for(size_t i=0;i<n;i++){if(!isfinite(x[i])||p[n+i]<=0)return 0;norm[i]=((double)x[i]-p[i])/p[n+i];}
 p+=2*n;const float *weight=p,*bias=p+w*n;p=bias+w;double mean=0,var=0;
 for(size_t i=0;i<w;i++){double z=bias[i];for(size_t j=0;j<n;j++)z+=weight[i*n+j]*norm[j];a[i]=z;mean+=z;}mean/=w;
 for(size_t i=0;i<w;i++){double z=a[i]-mean;var+=z*z;}var/=w;double inv=1/sqrt(var+1e-5);
 const float *gamma=p,*beta=p+w;p+=2*w;for(size_t i=0;i<w;i++)a[i]=silu((a[i]-mean)*inv*gamma[i]+beta[i]);
 weight=p;bias=p+h*w;p=bias+h;for(size_t i=0;i<h;i++){double z=bias[i];for(size_t j=0;j<w;j++)z+=weight[i*w+j]*a[j];b[i]=silu(z);}
 float result[DSE7_OUTPUTS];weight=p;bias=p+h;p=bias+1;double z=bias[0];for(size_t j=0;j<h;j++)z+=weight[j]*b[j];result[0]=(float)sigmoid(z);
 weight=p;bias=p+DSE7_CELLS*h;for(size_t i=0;i<DSE7_CELLS;i++){z=bias[i];for(size_t j=0;j<h;j++)z+=weight[i*h+j]*b[j];result[i+1]=(float)z;}
 for(size_t i=0;i<cap;i++)if(!isfinite(result[i]))return 0;
 memcpy(out,result,cap*sizeof(*out));return 1;
}
