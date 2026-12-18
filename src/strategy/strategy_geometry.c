#include "trading_bot/strategy_geometry.h"
#include <math.h>
#include <string.h>

_Static_assert(TB_STRATEGY_GEOMETRY_ABI==1u&&TB_HARMONIC_PATTERNS==6u,"geometry ABI");

static const struct {
 const char *name;
 double lo[4],hi[4];
} specs[TB_HARMONIC_PATTERNS]={
 {"gartley",{.618,.382,1.13,.786},{.618,.886,1.618,.786}},
 {"bat",{.382,.382,1.618,.886},{.5,.886,2.618,.886}},
 {"butterfly",{.786,.382,1.618,1.27},{.786,.886,2.618,1.27}},
 {"crab",{.382,.382,2.618,1.618},{.618,.886,3.618,1.618}},
 {"deep_crab",{.886,.382,2.,1.618},{.886,.886,3.618,1.618}},
 {"alternate_bat",{.382,.382,2.,1.13},{.382,.886,3.618,1.13}}
};

static int positive(double x){return isfinite(x)&&x>0;}
static int sign(double x){return (x>0)-(x<0);}
static int spec_index(unsigned pattern){
 for(unsigned i=0;i<TB_HARMONIC_PATTERNS;i++)if(pattern==(1u<<i))return (int)i;
 return -1;
}
static int point_ok(const tb_swing_point *p){return p&&positive(p->price)&&p->at;}

int tb_harmonic_spec(unsigned pattern,tb_harmonic_band out[4]){
 if(!out)return 0;
 memset(out,0,4*sizeof *out);
 int i=spec_index(pattern);
 if(i<0)return 0;
 for(unsigned j=0;j<4;j++)out[j]=(tb_harmonic_band){specs[i].lo[j],specs[i].hi[j]};
 return 1;
}

const char *tb_harmonic_name(unsigned pattern){
 int i=spec_index(pattern);
 return i<0?NULL:specs[i].name;
}

static int fib_evaluate(const tb_swing_point *origin,const tb_swing_point *terminus,double ratio,uint64_t valid_until,unsigned kind,tb_fib_level *out){
 if(!out)return 0;
 memset(out,0,sizeof *out);
 if(!point_ok(origin)||!point_ok(terminus)||origin->at>=terminus->at||valid_until<=terminus->at||origin->price==terminus->price)return 0;
 if(!isfinite(ratio)||(kind==TB_FIB_RETRACEMENT?(ratio<0||ratio>1):ratio<1))return 0;
 double level=kind==TB_FIB_RETRACEMENT?
   terminus->price+ratio*(origin->price-terminus->price):
   origin->price+ratio*(terminus->price-origin->price);
 if(!positive(level))return 0;
 *out=(tb_fib_level){.kind=kind,.direction=terminus->price>origin->price?1:-1,.ratio=ratio,.level=level,.valid_from=terminus->at,.valid_until=valid_until};
 return 1;
}

int tb_fib_retracement(const tb_swing_point *origin,const tb_swing_point *terminus,double ratio,uint64_t valid_until,tb_fib_level *out){
 return fib_evaluate(origin,terminus,ratio,valid_until,TB_FIB_RETRACEMENT,out);
}

int tb_fib_extension(const tb_swing_point *origin,const tb_swing_point *terminus,double ratio,uint64_t valid_until,tb_fib_level *out){
 return fib_evaluate(origin,terminus,ratio,valid_until,TB_FIB_EXTENSION,out);
}

int tb_harmonic_evaluate(const tb_swing_point points[5],double tolerance,uint64_t valid_until,tb_harmonic_match *out){
 if(!out)return 0;
 memset(out,0,sizeof *out);
 if(!points||!isfinite(tolerance)||tolerance<0||tolerance>.25||valid_until<=points[4].at)return 0;
 for(unsigned i=0;i<5;i++)if(!point_ok(&points[i])||(i&&points[i].at<=points[i-1].at))return 0;
 double legs[4]={points[1].price-points[0].price,points[2].price-points[1].price,points[3].price-points[2].price,points[4].price-points[3].price};
 int direction=sign(legs[0]);
 if(!direction)return 0;
 for(unsigned i=0;i<4;i++)if(sign(legs[i])!=direction*(i&1?-1:1))return 0;
 if(direction*(points[3].price-points[1].price)>0||direction*(points[4].price-points[2].price)>=0)return 0;
 double ratio[4]={fabs(legs[1]/legs[0]),fabs(legs[2]/legs[1]),fabs(legs[3]/legs[2]),fabs((points[4].price-points[1].price)/legs[0])};
 unsigned mask=0;double d_vs_x=direction*(points[4].price-points[0].price);
 for(unsigned k=0;k<TB_HARMONIC_PATTERNS;k++){
  int ok=1;
  for(unsigned i=0;i<4;i++)if(ratio[i]<specs[k].lo[i]*(1-tolerance)||ratio[i]>specs[k].hi[i]*(1+tolerance)){ok=0;break;}
  if(ok&&(specs[k].lo[3]<1?d_vs_x<=0:d_vs_x>=0))ok=0;
  if(ok)mask|=1u<<k;
 }
 if(!mask)return 0;
 *out=(tb_harmonic_match){.pattern_mask=mask,.direction=direction,.valid_from=points[4].at,.valid_until=valid_until};
 for(unsigned i=0;i<4;i++)out->ratio[i]=ratio[i];
 return 1;
}

int tb_harmonic_equivalent(const tb_harmonic_match *a,const tb_harmonic_match *b,double ratio_tolerance){
 if(!a||!b||!isfinite(ratio_tolerance)||ratio_tolerance<0||!a->pattern_mask||a->pattern_mask!=b->pattern_mask)return 0;
 if((a->direction!=1&&a->direction!=-1)||a->direction!=b->direction||a->valid_from>=a->valid_until||b->valid_from>=b->valid_until)return 0;
 for(unsigned i=0;i<4;i++)if(!positive(a->ratio[i])||!positive(b->ratio[i])||fabs(a->ratio[i]-b->ratio[i])>ratio_tolerance)return 0;
 return 1;
}
