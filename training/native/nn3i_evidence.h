#ifndef TB_NN3I_EVIDENCE_H
#define TB_NN3I_EVIDENCE_H
#include <stddef.h>
#include <stdint.h>
#include <math.h>
/* Research only. Caller pins scope, schema, policy, normalizer and corpus.
 * Rows are sorted by origin, one row per origin for this candidate.
 * Evidence is not authenticated HF-X membership or broker settlement. */
typedef struct {uint64_t scope,schema,regime,origin,settled;unsigned train;const double *x;double lo,hi;} tb_i_row;
typedef struct {size_t dims,min_blocks,min_per_block;uint64_t block_ms;const double *weights;double radius,axis,margin,min_win;} tb_i_policy;
enum {TB_I_UNRESOLVED=0,TB_I_POSITIVE=1,TB_I_NEGATIVE=2};
typedef struct {unsigned state;size_t used,blocks;double lower,upper,win;} tb_i_result;
static inline int tb_i_distance(const double *a,const double *b,const double *w,size_t n,double *rms,double *axis){
 if(!a||!b||!w||!n||!rms||!axis)return 0;
 double s=0,t=0,m=0;
 for(size_t i=0;i<n;i++){if(!isfinite(a[i])||!isfinite(b[i])||!isfinite(w[i])||w[i]<=0)return 0;double d=fabs(a[i]-b[i]);s+=w[i]*d*d;t+=w[i];m=fmax(m,d);}
 if(!isfinite(s)||!isfinite(t)||!isfinite(m)||t<=0)return 0;
 *rms=sqrt(s/t);*axis=m;return isfinite(*rms);
}
static inline int tb_i_block(tb_i_result *z,size_t n,size_t wins,double lo,double hi,const tb_i_policy *p){
 if(!isfinite(lo)||!isfinite(hi))return 0;
 if(n<p->min_per_block)return 1;
 double l=lo/n,u=hi/n,w=(double)wins/n;
 if(!z->blocks){z->lower=l;z->upper=u;z->win=w;}else{z->lower=fmin(z->lower,l);z->upper=fmax(z->upper,u);z->win=fmin(z->win,w);}
 z->blocks++;return 1;
}
static inline int tb_i_evidence(const tb_i_row *rows,size_t count,const tb_i_row *q,const tb_i_policy *p,tb_i_result *out){
 if(!out)return 0;
 *out=(tb_i_result){0};
 if((count&&!rows)||!q||!p||!q->scope||!q->schema||!q->regime||!q->origin||!p->block_ms||p->min_blocks<2||!p->min_per_block||!isfinite(p->radius)||p->radius<0||!isfinite(p->axis)||p->axis<0||!isfinite(p->margin)||p->margin<0||!isfinite(p->min_win)||p->min_win<.5||p->min_win>1)return 0;
 double d,a;if(!tb_i_distance(q->x,q->x,p->weights,p->dims,&d,&a))return 0;
 tb_i_result z={0};uint64_t last=0,key=0;size_t n=0,wins=0;double lo=0,hi=0;
 for(size_t i=0;i<count;i++){
  const tb_i_row *r=rows+i;
  if(i&&r->origin<=rows[i-1].origin)return 0;
  if(r->scope!=q->scope||r->schema!=q->schema||r->regime!=q->regime||r->train!=1)continue;
  if(!r->origin||r->origin>=r->settled||r->settled>=q->origin||!isfinite(r->lo)||!isfinite(r->hi)||r->lo>r->hi)continue;
  if(!tb_i_distance(r->x,q->x,p->weights,p->dims,&d,&a))return 0;
  if(d>p->radius||a>p->axis||r->origin<=last||r->origin/p->block_ms!=r->settled/p->block_ms)continue;
  uint64_t k=r->origin/p->block_ms;
  if(n&&k!=key){if(!tb_i_block(&z,n,wins,lo,hi,p))return 0;n=wins=0;lo=hi=0;}
  key=k;n++;wins+=(r->lo>0);lo+=r->lo;hi+=r->hi;z.used++;last=r->settled;
 }
 if(n&&!tb_i_block(&z,n,wins,lo,hi,p))return 0;
 if(z.blocks>=p->min_blocks){if(z.upper< -p->margin)z.state=TB_I_NEGATIVE;else if(z.lower>p->margin&&z.win>=p->min_win)z.state=TB_I_POSITIVE;}else z.lower=z.upper=z.win=0;
 *out=z;return 1;
}
/* An unresolved candidate may be consulted, never a negative one. */
static inline int tb_i_nn_allowed(unsigned eligible,unsigned state){return eligible==1&&state==TB_I_UNRESOLVED;}
#endif
