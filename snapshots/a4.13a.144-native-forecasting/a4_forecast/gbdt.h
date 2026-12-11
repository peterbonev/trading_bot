#ifndef A4_GBDT_H
#define A4_GBDT_H
#include <math.h>
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#define A4G_D 32
#define A4G_T 64
#define A4G_BINS 16
/* Depth-two Newton boosted binary logistic trees. Fixed heap-index layout. */
typedef struct {int feature; double threshold,value;} a4g_node;
typedef struct {size_t d,n;double bias,rate; a4g_node tree[A4G_T][7];} a4g_model;
typedef struct {double threshold,net;size_t accepted;} a4g_policy;
static inline double a4g_sigmoid(double z){return z>=0?1/(1+exp(-z)):exp(z)/(1+exp(z));}
static inline int a4g_tree(const a4g_node t[7],const double *x,size_t d,double *out){
 size_t k=0;for(unsigned depth=0;depth<=2;depth++){a4g_node a=t[k];if(a.feature==-1){if(!isfinite(a.value))return 0;*out=a.value;return 1;}if(depth==2||a.feature<0||(size_t)a.feature>=d||!isfinite(a.threshold))return 0;k=2*k+1+(x[a.feature]>a.threshold);}return 0;
}
static inline int a4g_predict(const a4g_model *m,const double *x,double *out){
 if(!m||!x||!out||!m->d||m->d>A4G_D||!m->n||m->n>A4G_T||!isfinite(m->bias)||!isfinite(m->rate)||m->rate<=0||m->rate>1)return 0;
 for(size_t j=0;j<m->d;j++)if(!isfinite(x[j]))return 0;
 double z=m->bias;for(size_t i=0;i<m->n;i++){double v;if(!a4g_tree(m->tree[i],x,m->d,&v))return 0;z+=m->rate*v;if(!isfinite(z))return 0;}*out=a4g_sigmoid(z);return 1;
}
/* Training-only scratch. Deterministic equal-width split grid, L2 regularized
 * Newton gain. No claim of global optimality; all rows in a node share a leaf. */
typedef struct {const double *x,*g,*h;size_t n,d,minleaf;double l2;unsigned char *group;a4g_node *tree;} a4g_work;
static inline void a4g_grow(a4g_work *w,unsigned node,unsigned depth){
 double G=0,H=0;size_t n=0;for(size_t i=0;i<w->n;i++)if(w->group[i]==node){G+=w->g[i];H+=w->h[i];n++;}
 w->tree[node]=(a4g_node){-1,0,fmax(-5,fmin(5,G/(H+w->l2)))};
 if(depth==2||n/2<w->minleaf)return;
 double best=1e-12,th=0;int feature=-1;
 for(size_t j=0;j<w->d;j++){
  double lo=INFINITY,hi=-INFINITY;for(size_t i=0;i<w->n;i++)if(w->group[i]==node){double v=w->x[i*w->d+j];lo=fmin(lo,v);hi=fmax(hi,v);}if(!(hi>lo)||!isfinite(hi-lo))continue;
  for(unsigned b=1;b<A4G_BINS;b++){
   double t=lo+(hi-lo)*b/A4G_BINS,gl=0,hl=0;size_t nl=0;
   for(size_t i=0;i<w->n;i++)if(w->group[i]==node&&w->x[i*w->d+j]<=t){gl+=w->g[i];hl+=w->h[i];nl++;}
   if(nl<w->minleaf||n-nl<w->minleaf)continue;
   double gr=G-gl,hr=fmax(0,H-hl),gain=gl*gl/(hl+w->l2)+gr*gr/(hr+w->l2)-G*G/(H+w->l2);
   if(gain>best){best=gain;th=t;feature=(int)j;}
  }
 }
 if(feature<0)return;
 w->tree[node]=(a4g_node){feature,th,0};for(size_t i=0;i<w->n;i++)if(w->group[i]==node)w->group[i]=(unsigned char)(2*node+1+(w->x[i*w->d+(size_t)feature]>th));
 a4g_grow(w,2*node+1,depth+1);a4g_grow(w,2*node+2,depth+1);
}
/* Labels are exactly 0/1: positive realized net P&L of deterministic proposal.
 * Caller freezes chronological prefix, purges crossing outcome horizons. */
static inline int a4g_fit(const double *x,const unsigned char *y,size_t n,size_t d,size_t trees,double rate,double l2,size_t minleaf,a4g_model *out){
 if(!x||!y||!out||n<60||!d||d>A4G_D||n>SIZE_MAX/d/sizeof(double)||!trees||trees>A4G_T||!isfinite(rate)||rate<=0||rate>1||!isfinite(l2)||l2<=0||minleaf<2||minleaf>n/2)return 0;
 size_t positives=0;for(size_t i=0;i<n;i++){if(y[i]>1)return 0;positives+=y[i];for(size_t j=0;j<d;j++)if(!isfinite(x[i*d+j]))return 0;}if(!positives||positives==n)return 0;
 double *z=malloc(n*sizeof *z),*g=malloc(n*sizeof *g),*h=malloc(n*sizeof *h);unsigned char *group=malloc(n);int ok=0;a4g_model m={0};
 if(!z||!g||!h||!group)goto done;
 m.d=d;m.n=trees;m.rate=rate;m.bias=log((double)positives/(n-positives));for(size_t i=0;i<n;i++)z[i]=m.bias;
 for(size_t k=0;k<trees;k++){
  for(size_t i=0;i<n;i++){double p=a4g_sigmoid(z[i]);g[i]=y[i]-p;h[i]=fmax(1e-12,p*(1-p));group[i]=0;}
  for(int j=0;j<7;j++)m.tree[k][j].feature=-1;
  a4g_work w={x,g,h,n,d,minleaf,l2,group,m.tree[k]};a4g_grow(&w,0,0);
  for(size_t i=0;i<n;i++){double v;if(!a4g_tree(m.tree[k],x+i*d,d,&v))goto done;z[i]+=rate*v;}
 }
 *out=m;ok=1;
 done:free(z);free(g);free(h);free(group);return ok;
}
/* Validation-only threshold selection, fixed candidate grid, net P&L in
 * consistent units. Reject all if no positive validation result meets coverage.
 * Not a portfolio replay: overlapping positions and capital constraints absent. */
static inline int a4g_select(const double *p,const double *net,size_t n,size_t minaccepted,a4g_policy *out){
 if(!p||!net||!out||!n||!minaccepted||minaccepted>n)return 0;
 for(size_t i=0;i<n;i++)if(!isfinite(p[i])||p[i]<0||p[i]>1||!isfinite(net[i]))return 0;
 a4g_policy best={2,0,0};for(unsigned k=1;k<=19;k++){double t=k*.05,s=0;size_t count=0;for(size_t i=0;i<n;i++)if(p[i]>=t){s+=net[i];count++;}if(!isfinite(s))return 0;if(count>=minaccepted&&s>best.net)best=(a4g_policy){t,s,count};}*out=best;return 1;
}
#endif
