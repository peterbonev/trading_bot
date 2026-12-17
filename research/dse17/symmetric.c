#include "symmetric.h"
#include <math.h>
#include <string.h>
_Static_assert(DSE8_WEIGHTS==(DSE8_INPUT+1)*64+65*32+33*32+33*16+17*16+17*16,"capacity parity");
int dse8_forward(const double *weights,size_t count,const double *prepared,size_t n,double *out,size_t cap){
 if(!out||cap!=DSE8_OUTPUT)return 0;
 memset(out,0,cap*sizeof(*out));
 if(!weights||count!=DSE8_WEIGHTS||!prepared||n!=DSE8_INPUT)return 0;
 for(size_t i=0;i<n;++i)if(!isfinite(prepared[i]))return 0;
 for(size_t i=0;i<count;++i)if(!isfinite(weights[i]))return 0;
 const unsigned widths[]={DSE8_INPUT,64,32,32,16,16,DSE8_OUTPUT};
 double buf[2][64];const double *x=prepared,*w=weights;
 for(unsigned l=0;l<6;++l){
  double *y=buf[l%2];unsigned ni=widths[l],no=widths[l+1];
  for(unsigned j=0;j<no;++j,w+=ni+1){
   double z=w[ni];for(unsigned i=0;i<ni;++i)z+=w[i]*x[i];
   if(!isfinite(z))return 0;
   y[j]=(l<5&&z<0)?0:z;
  }
  x=y;
 }
 memcpy(out,x,cap*sizeof(*out));return 1;
}
