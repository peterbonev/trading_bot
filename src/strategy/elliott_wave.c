#include "trading_bot/elliott_wave.h"
#include <math.h>
#include <string.h>

_Static_assert(TB_ELLIOTT_ABI==1u&&TB_ELLIOTT_MAX_HYPOTHESES>=729u,"Elliott ABI");

static int positive(double x){return isfinite(x)&&x>0;}
static int sign(double x){return (x>0)-(x<0);}
static int pivot_ok(const tb_confirmed_pivot *p,uint64_t asof){
 return p&&positive(p->price)&&p->at&&p->confirmed_at>=p->at&&p->confirmed_at<=asof&&(p->polarity==1||p->polarity==-1);
}

static int evaluate_points(const tb_confirmed_pivot points[6],uint64_t asof,uint64_t valid_until,tb_elliott_match *out){
 if(!out)return 0;
 memset(out,0,sizeof *out);
 if(!points||asof>=valid_until)return 0;
 for(unsigned i=0;i<6;i++)if(!pivot_ok(&points[i],asof)||(i&&points[i].at<=points[i-1].at))return 0;
 int direction=sign(points[1].price-points[0].price);
 if(!direction)return 0;
 for(unsigned i=0;i<6;i++)if(points[i].polarity!=direction*(i&1?1:-1))return 0;
 double x[6],l[5];
 for(unsigned i=0;i<6;i++)x[i]=(double)direction*(points[i].price-points[0].price);
 for(unsigned i=0;i<5;i++)l[i]=x[i+1]-x[i];
 if(!(l[0]>0&&l[1]<0&&l[2]>0&&l[3]<0&&l[4]>0))return 0;
 if(x[2]<=0||x[3]<=x[1]||x[4]<=x[1]||x[5]<=x[3]||l[2]<fmin(l[0],l[4]))return 0;
 double ratios[4]={-l[1]/l[0],l[2]/l[0],-l[3]/l[2],l[4]/l[0]};
 if(!isfinite(ratios[0])||!isfinite(ratios[1])||!isfinite(ratios[2])||!isfinite(ratios[3])||ratios[0]<=0||ratios[1]<=0||ratios[2]<=0||ratios[3]<=0)return 0;
 uint64_t valid_from=points[0].confirmed_at;
 for(unsigned i=1;i<6;i++)if(points[i].confirmed_at>valid_from)valid_from=points[i].confirmed_at;
 if(valid_from>asof||valid_from>=valid_until)return 0;
 *out=(tb_elliott_match){.direction=direction,.valid_from=valid_from,.valid_until=valid_until};
 for(unsigned i=0;i<4;i++)out->ratio[i]=ratios[i];
 return 1;
}

int tb_elliott_evaluate(const tb_confirmed_pivot points[6],uint64_t asof,uint64_t valid_until,tb_elliott_match *out){
 return evaluate_points(points,asof,valid_until,out);
}

int tb_elliott_equivalent(const tb_elliott_match *a,const tb_elliott_match *b,double ratio_tolerance){
 if(!a||!b||!isfinite(ratio_tolerance)||ratio_tolerance<0||(a->direction!=1&&a->direction!=-1)||a->direction!=b->direction)return 0;
 if(a->valid_from>=a->valid_until||b->valid_from>=b->valid_until)return 0;
 for(unsigned i=0;i<4;i++)if(!positive(a->ratio[i])||!positive(b->ratio[i])||fabs(a->ratio[i]-b->ratio[i])>ratio_tolerance)return 0;
 return 1;
}

typedef struct {
 const tb_confirmed_pivot *pivots;
 uint64_t asof,valid_until;
 double dedup_tolerance;
 size_t start,count,selected[6];
 size_t *found;
 tb_elliott_hypothesis *temp;
} search_state;

static void visit(search_state *s,unsigned depth,size_t start,unsigned max_skip){
 if(depth==6){
  tb_confirmed_pivot chosen[6];
  for(unsigned i=0;i<6;i++)chosen[i]=s->pivots[s->selected[i]];
  tb_elliott_match match;
  if(!evaluate_points(chosen,s->asof,s->valid_until,&match))return;
  for(size_t i=0;i<*s->found;i++)if(tb_elliott_equivalent(&match,&s->temp[i].geometry,s->dedup_tolerance))return;
  tb_elliott_hypothesis *h=&s->temp[(*s->found)++];
  memset(h,0,sizeof *h);h->geometry=match;
  for(unsigned i=0;i<6;i++)h->indices[i]=s->selected[i];
  return;
 }
 size_t stop=start+max_skip;
 if(stop>=s->count)stop=s->count-1;
 for(size_t relative=start;relative<=stop;relative++){
  size_t absolute=s->start+relative;
  if(depth&&s->pivots[absolute].polarity==s->pivots[s->selected[depth-1]].polarity)continue;
  s->selected[depth]=absolute;
  visit(s,depth+1,relative+1,max_skip);
 }
}

int tb_elliott_decompose(const tb_confirmed_pivot *pivots,size_t n,uint64_t asof,uint64_t valid_until,unsigned max_skip,double dedup_tolerance,tb_elliott_hypothesis *out,size_t cap,size_t *required){
 if(!required)return 0;
 *required=0;
 if(!pivots||!out||n<6||max_skip>TB_ELLIOTT_MAX_SKIP||!isfinite(dedup_tolerance)||dedup_tolerance<0||dedup_tolerance>.25||asof>=valid_until)return 0;
 for(size_t i=0;i<n;i++)if(!pivot_ok(&pivots[i],asof)||(i&&pivots[i].at<=pivots[i-1].at))return 0;
 tb_elliott_hypothesis temp[TB_ELLIOTT_MAX_HYPOTHESES];size_t found=0;
 search_state state={.pivots=pivots,.asof=asof,.valid_until=valid_until,.dedup_tolerance=dedup_tolerance,.start=n>TB_ELLIOTT_WINDOW?n-TB_ELLIOTT_WINDOW:0,.count=n<16?n:TB_ELLIOTT_WINDOW,.found=&found,.temp=temp};
 visit(&state,0,0,max_skip);
 *required=found;
 if(!found||cap<found)return 0;
 memcpy(out,temp,found*sizeof *out);
 return 1;
}
