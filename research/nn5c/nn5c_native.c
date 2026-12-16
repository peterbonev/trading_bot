/* Standalone C11 economic reasoning primitives. Not a broker/HF-X adapter.
 * Layout: q[channel][candidate][3] = p, gain, loss; r[channel][candidate].
 * Return 0 for successful pooling; -1 invalid. Selection returns candidate index,
 * -1 for ABSTAIN, -2 for invalid. An external qualified policy and admitted mask
 * are mandatory; mask is only an interface for a future HF-X authority adapter.
 */
#include <stddef.h>
#include <math.h>
#include <stdint.h>
#define MAX_CHANNELS 256u
#define MAX_CANDIDATES 256u
int nn5c_pool(const float *q,const float *r,size_t channels,size_t candidates,float *out){
 if(!q||!r||!out||channels==0||channels>MAX_CHANNELS||candidates==0||candidates>MAX_CANDIDATES)return -1;
 /* Validate the whole tensor before publishing any output. */
 for(size_t c=0;c<candidates;++c){
  double mass=0.;
  for(size_t e=0;e<channels;++e){size_t i=e*candidates+c;double w=r[i],p=q[3*i],g=q[3*i+1],l=q[3*i+2];
   if(!isfinite(w)||w<0||w>1||!isfinite(p)||p<0||p>1||!isfinite(g)||g<0||!isfinite(l)||l<0)return -1;
   mass+=w;
  }
  if(!(mass>0))return -1;
 }
 for(size_t c=0;c<candidates;++c){
  double wp=0.,wn=0.,gain=0.,loss=0.;
  for(size_t e=0;e<channels;++e){size_t i=e*candidates+c;double w=r[i],p=q[3*i],g=q[3*i+1],l=q[3*i+2];wp+=w*p;wn+=w*(1.-p);gain+=w*p*g;loss+=w*(1.-p)*l;}
  out[3*c]=(float)(wp/(wp+wn));out[3*c+1]=(float)(wp>0?gain/wp:0);out[3*c+2]=(float)(wn>0?loss/wn:0);
 }
 return 0;
}
int nn5c_choose(const float *q,const float *unc,const uint8_t *admitted,size_t candidates,double k,double threshold,int policy_qualified){
 if(!q||!unc||!admitted||!candidates||candidates>MAX_CANDIDATES||!isfinite(k)||k<0||isnan(threshold)||threshold<0||(policy_qualified!=0&&policy_qualified!=1))return -2;
 for(size_t c=0;c<candidates;++c){double p=q[3*c],g=q[3*c+1],l=q[3*c+2],s=unc[c];if(!isfinite(p)||p<0||p>1||!isfinite(g)||g<0||!isfinite(l)||l<0||!isfinite(s)||s<0||admitted[c]>1)return -2;}
 if(!policy_qualified||isinf(threshold))return -1;
 int best=-1;double best_score=threshold;
 for(size_t c=0;c<candidates;++c){if(!admitted[c])continue;double p=q[3*c],g=q[3*c+1],l=q[3*c+2],score=p*g-(1.-p)*l-k*unc[c];if(score>best_score){best_score=score;best=(int)c;}}
 return best;
}
