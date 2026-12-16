#include "moments.h"
#include <math.h>
#include <string.h>
static int prob(double x){return isfinite(x)&&x>=0.0&&x<=1.0;}
int dse6_expand(const dse6_moments *in,size_t n,dse6_utility *out,size_t cap){
 if(!out||cap!=DSE6_CELLS)return 0;
 memset(out,0,sizeof(*out)*DSE6_CELLS);
 if(!in||n!=DSE6_TRADE_CELLS)return 0;
 for(size_t i=0;i<n;++i){
  const dse6_moments m=in[i];
  if(!prob(m.probability)||!prob(m.tail)||!isfinite(m.positive)||!isfinite(m.negative)||m.positive<0||m.negative<0||!isfinite(m.positive-m.negative))return 0;
 }
 for(size_t i=0;i<n;++i){out[i+DSE6_HORIZONS].expected=in[i].positive-in[i].negative;out[i+DSE6_HORIZONS].tail=in[i].tail;}
 return 1;
}
