#include "nn_internal.h"
#include <math.h>
#include <string.h>
const unsigned tb_me_horizons[TB_ME_HORIZONS]={5,15,30,60};
_Static_assert(TB_ME_NUMERIC==TB_FRAMES*TB_RATIO_WIDTH+TB_OBS_FEATURES,"numeric ABI");
_Static_assert(TB_ME_INPUT==TB_ME_NUMERIC+TB_FRAMES*TB_RATIO_WIDTH,"mask ABI");
_Static_assert(TB_ME_WEIGHTS==(TB_ME_INPUT+1)*64+65*32+33*32+33*16+17*16+17*16,"weight ABI");
static int cat(unsigned i,double x){
 if(i==TB_R_REGIME||i==TB_R_DI||(i>=TB_R_CROSS&&i<TB_R_PATTERN))return x==-1||x==0||x==1;
 if(i>=TB_R_PATTERN&&i<TB_R_BODY)return x==0||x==1;
 return 1;
}
int tb_me_values(const tb_ratio_packet *p,const tb_me_normalizer *n,const uint64_t required[TB_FRAMES],double out[TB_ME_INPUT]){
 if(!out)return 0;
 memset(out,0,TB_ME_INPUT*sizeof *out);
 if(!p||!n||!required||!n->mean||!n->scale||n->n<TB_ME_NUMERIC||!n->fit_end||n->fit_end>=p->origin)return 0;
 double x[TB_ME_INPUT]={0};unsigned j=0;
 for(unsigned f=0;f<TB_FRAMES;f++){
  if(!(required[f]&1)||required[f]>>TB_RATIO_WIDTH||(p->frame[f].mask&required[f])!=required[f])return 0;
  for(unsigned i=0;i<TB_RATIO_WIDTH;i++,j++){
   unsigned valid=(unsigned)((p->frame[f].mask>>i)&1);x[TB_ME_NUMERIC+j]=valid;
   if(valid){if(!cat(i,p->frame[f].v[i]))return 0;x[j]=p->frame[f].v[i];}
  }
 }
 for(unsigned i=0;i<TB_OBS_FEATURES;i++,j++)x[j]=p->trailing.v[i];
 for(unsigned i=0;i<TB_ME_NUMERIC;i++){
  if(!isfinite(n->mean[i])||!isfinite(n->scale[i])||n->scale[i]<=0)return 0;
  if(i>=TB_FRAMES*TB_RATIO_WIDTH||x[TB_ME_NUMERIC+i]){x[i]=(x[i]-n->mean[i])/n->scale[i];if(!isfinite(x[i]))return 0;}
 }
 memcpy(out,x,sizeof x);return 1;
}
int tb_me_prepare(const tb_ratio_packet *p,const tb_me_normalizer *n,const uint64_t required[TB_FRAMES],double out[TB_ME_INPUT]){
 if(!out)return 0;
 memset(out,0,TB_ME_INPUT*sizeof *out);
 unsigned char bytes[TB_RATIO_WIRE_BYTES];
 if(!n||n->abi!=TB_ME_ABI||n->n!=TB_ME_NUMERIC||!tb_ratio_pack(p,bytes,sizeof bytes))return 0;
 return tb_me_values(p,n,required,out);
}
static int dense(const double *x,unsigned ni,const double *w,unsigned no,int relu,double *y){
 for(unsigned j=0;j<no;j++,w+=ni+1){double z=w[ni];for(unsigned i=0;i<ni;i++)z+=w[i]*x[i];if(!isfinite(z))return 0;y[j]=relu&&z<0?0:z;}
 return 1;
}
static double sig(double x){if(x>=0)return 1/(1+exp(-x));double z=exp(x);return z/(1+z);}
static double positive(double x){return fmax(x,0)+log1p(exp(-fabs(x)));}
static void simplex(double *v,unsigned n){double m=v[0],sum=0;for(unsigned i=1;i<n;i++)m=fmax(m,v[i]);for(unsigned i=0;i<n;i++){v[i]=exp(v[i]-m);sum+=v[i];}for(unsigned i=0;i<n;i++)v[i]/=sum;}
static int predict(const tb_me_model *m,const tb_ratio_packet *p,const double *x,unsigned width,tb_me_output *out){
 const unsigned widths[]={width,64,32,32,16,16,TB_ME_OUTPUT};double buf[2][64];const double *w=m->weights;
 for(unsigned l=0;l<6;l++){double *y=buf[l%2];if(!dense(x,widths[l],w,widths[l+1],l<5,y))return 0;w+=(widths[l]+1)*widths[l+1];x=y;}
 out->valid=UINT32_C(0xffff);memcpy(out->v,x,sizeof out->v);
 for(unsigned h=0;h<TB_ME_HORIZONS;h++){
  double *v=out->v+4*h;
  switch(m->method){
   case TB_ME_TREND: simplex(v,3);break;
   case TB_ME_MOMENTUM: v[3]=sig(v[3]);break;
   case TB_ME_VOLATILITY: simplex(v,3);v[3]=positive(v[3]);break;
   case TB_ME_FIBONACCI:{
    const unsigned fields[]={TB_R_PIVOT,TB_R_PIVOT+1,TB_R_PIVOT+4,TB_R_PIVOT};
    for(unsigned i=0;i<4;i++){if(!(p->frame[4].mask&(UINT64_C(1)<<fields[i]))){v[i]=0;out->valid&=~(UINT32_C(1)<<(4*h+i));}else if(i<3)v[i]=sig(v[i]);}break;}
   case TB_ME_CANDLES: simplex(v,4);break;
   case TB_ME_WAVE: case TB_ME_CONFLUENCE: simplex(v,3);v[3]=sig(v[3]);break;
   case TB_ME_EXCURSION: v[0]=positive(v[0]);v[1]=positive(v[1]);v[2]=sig(v[2])*v[0]-(1-sig(v[2]))*v[1];v[3]=sig(v[3]);break;
   default:return 0;
  }
 }
 for(unsigned i=0;i<TB_ME_OUTPUT;i++)if(!isfinite(out->v[i]))return 0;
 return 1;
}
int tb_me_prepared(const tb_me_bank *b,const tb_ratio_packet *p,const double *x,unsigned width,unsigned abi,size_t weights,tb_me_result *out){
 if(!out)return 0;
 memset(out,0,sizeof *out);if(!b||!p||!b->generation)return 0;
 tb_me_result z={.origin=p->origin,.generation=b->generation,.abi=abi};
 for(unsigned i=0;i<TB_ME_EXPERTS;i++){
  const tb_me_model *m=b->model+i;if(!m->weights||m->n!=weights||m->method!=i||m->abi!=abi||m->generation!=b->generation||m->fit_end!=b->normalizer.fit_end)return 0;
  if(!predict(m,p,x,width,z.expert+i))return 0;
 }
 *out=z;return 1;
}
int tb_me_infer(const tb_me_bank *b,const tb_ratio_packet *p,tb_me_result *out){
 if(!out)return 0;
 memset(out,0,sizeof *out);if(!b)return 0;
 double x[TB_ME_INPUT];if(!tb_me_prepare(p,&b->normalizer,b->required,x))return 0;
 return tb_me_prepared(b,p,x,TB_ME_INPUT,TB_ME_ABI,TB_ME_WEIGHTS,out);
}
