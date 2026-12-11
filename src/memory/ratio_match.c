#include "trading_bot/ratio_match.h"
#include <math.h>
static int discrete(unsigned i){return i==TB_R_AGE||i==TB_R_REGIME||i==TB_R_DI||(i>=TB_R_CROSS&&i<TB_R_BODY);}
static int categorical(const tb_ratio_packet *p){
 for(unsigned f=0;f<6;f++)for(unsigned i=1;i<55;i++)if((p->frame[f].mask>>i)&1){
  double x=p->frame[f].v[i];
  if(i==TB_R_REGIME||i==TB_R_DI||(i>=TB_R_CROSS&&i<TB_R_PATTERN)){if(x!=-1&&x!=0&&x!=1)return 0;}
  if(i>=TB_R_PATTERN&&i<TB_R_BODY&&x!=0&&x!=1)return 0;
 }
 return 1;
}
static int policy_ok(const tb_match_policy *p){
 if(!p||!p->max_age)return 0;
 for(unsigned i=0;i<55;i++)if(!isfinite(p->ratio[i])||p->ratio[i]<0||(discrete(i)&&p->ratio[i]!=0))return 0;
 for(unsigned i=0;i<6;i++)if(!isfinite(p->trailing[i])||p->trailing[i]<0||p->required[i]>>55||!(p->required[i]&1))return 0;
 return 1;
}
static int compare(double a,double b,double tol,double *score,int *exact){
 if(a==b)return 1;
 *exact=0;double d=fabs(a-b);if(!isfinite(d)||d>tol||tol==0)return 0;
 *score=fmax(*score,d/tol);return 1;
}
typedef struct {const tb_ratio_packet *q;const tb_match_policy *p;tb_match_result best;} search_ctx;
static HRStatus member(void *opaque,const HRNodeMember *m,const unsigned char *raw,size_t n){
 search_ctx *c=opaque;tb_ratio_packet z;const tb_ratio_packet *q=c->q;const tb_match_policy *p=c->p;
 c->best.examined++;
 if(!tb_ratio_unpack(raw,n,&z)||!categorical(&z)||z.origin>=m->attached_at)return HR_ERR_INVALID;
 if(q->origin-m->attached_at>p->max_age)return HR_OK;
 double score=0;int exact=1;
 for(unsigned f=0;f<6;f++){
  if(z.frame[f].mask!=q->frame[f].mask)return HR_OK;
  for(unsigned i=0;i<55;i++)if((q->frame[f].mask>>i)&1)if(!compare(q->frame[f].v[i],z.frame[f].v[i],p->ratio[i],&score,&exact))return HR_OK;
 }
 for(unsigned i=0;i<1902;i++)if(!compare(q->trailing.v[i],z.trailing.v[i],p->trailing[i%6],&score,&exact))return HR_OK;
 unsigned kind=exact?TB_MATCH_EXACT:TB_MATCH_APPROX;c->best.matched++;
 /* Sorted membership makes the lowest stable NodeID the deterministic tie-break. */
 if(kind>c->best.kind||(kind==c->best.kind&&score<c->best.score)){
  c->best.kind=kind;c->best.score=score;c->best.ref=m->ref;c->best.attached_at=m->attached_at;
 }
 return HR_OK;
}
HRStatus tb_ratio_search(const HRNodeStore *s,const HRNodeMembership *v,const tb_ratio_packet *q,const tb_match_policy *p,tb_match_result *out){
 if(!out)return HR_ERR_NULL;
 *out=(tb_match_result){0};if(!s||!v||!q||!p)return HR_ERR_NULL;
 unsigned char bytes[TB_RATIO_WIRE_BYTES];if(!policy_ok(p)||!tb_ratio_pack(q,bytes,sizeof bytes)||!categorical(q)||!v->asof||v->asof>=q->origin)return HR_ERR_INVALID;
 for(unsigned f=0;f<6;f++)if((q->frame[f].mask&p->required[f])!=p->required[f])return HR_ERR_INVALID;
 search_ctx c={.q=q,.p=p};HRStatus st=hr_node_visit_members(s,TB_RATIO_SCHEMA,v,member,&c);if(st!=HR_OK)return st;
 *out=c.best;return HR_OK;
}
