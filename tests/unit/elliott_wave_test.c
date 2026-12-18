#include "trading_bot/elliott_wave.h"

#include <assert.h>
#include <math.h>
#include <stdio.h>

static const double up_prices[6]={200.,210.,208.,224.,220.8,232.8};

static void canonical(tb_confirmed_pivot p[6],int direction,double scale,double shift){
 for(unsigned i=0;i<6;i++){
  double raw=direction>0?up_prices[i]:400.-up_prices[i];
  p[i]=(tb_confirmed_pivot){.price=raw*scale+shift,.at=1000u+i*10u,.confirmed_at=1005u+i*10u,.polarity=direction*(i&1?1:-1)};
 }
}

static void evaluate_contracts(void){
 tb_confirmed_pivot up[6],down[6],scaled[6];tb_elliott_match m,d,s;
 canonical(up,1,1.,0.);canonical(down,-1,1.,0.);canonical(scaled,1,2.5,1000.);
 assert(tb_elliott_evaluate(up,1100,1200,&m)&&m.direction==1&&m.valid_from==1055&&m.valid_until==1200);
 const double expected[4]={.2,1.6,.2,1.2};
 for(unsigned i=0;i<4;i++)assert(fabs(m.ratio[i]-expected[i])<1e-12);
 assert(tb_elliott_evaluate(down,1100,1200,&d)&&d.direction==-1);
 assert(tb_elliott_evaluate(scaled,1100,1200,&s)&&s.direction==1);
 for(unsigned i=0;i<4;i++)assert(fabs(d.ratio[i]-m.ratio[i])<1e-12&&fabs(s.ratio[i]-m.ratio[i])<1e-12);
 assert(tb_elliott_equivalent(&m,&s,1e-12)&&!tb_elliott_equivalent(&m,&d,1e-12)&&!tb_elliott_equivalent(&m,&s,-1));

 tb_elliott_match bad={.direction=9};tb_confirmed_pivot q[6];
 canonical(q,1,1.,0.);q[1].at=q[0].at;assert(!tb_elliott_evaluate(q,1100,1200,&bad)&&bad.direction==0);
 canonical(q,1,1.,0.);q[1].confirmed_at=q[1].at-1;assert(!tb_elliott_evaluate(q,1100,1200,&bad));
 canonical(q,1,1.,0.);q[5].confirmed_at=1201;assert(!tb_elliott_evaluate(q,1100,1200,&bad));
 canonical(q,1,1.,0.);q[0].price=0;assert(!tb_elliott_evaluate(q,1100,1200,&bad));
 canonical(q,1,1.,0.);q[0].price=NAN;assert(!tb_elliott_evaluate(q,1100,1200,&bad));
 canonical(q,1,1.,0.);q[0].polarity=1;assert(!tb_elliott_evaluate(q,1100,1200,&bad));
 canonical(q,1,1.,0.);q[1].price=q[0].price;assert(!tb_elliott_evaluate(q,1100,1200,&bad));
 assert(!tb_elliott_evaluate(up,1100,1100,&bad)&&!tb_elliott_evaluate(up,1100,1200,NULL));
 canonical(q,1,1.,0.);q[2].price=199.;assert(!tb_elliott_evaluate(q,1100,1200,&bad));
 canonical(q,1,1.,0.);q[3].price=210.;assert(!tb_elliott_evaluate(q,1100,1200,&bad));
 canonical(q,1,1.,0.);q[4].price=210.;assert(!tb_elliott_evaluate(q,1100,1200,&bad));
 canonical(q,1,1.,0.);q[5].price=224.;assert(!tb_elliott_evaluate(q,1100,1200,&bad));
 canonical(q,1,1.,0.);q[2].price=211.;assert(!tb_elliott_evaluate(q,1100,1200,&bad));
 canonical(q,1,1.,0.);const double short_wave3[6]={200.,210.,208.,215.,212.,227.};
 for(unsigned i=0;i<6;i++)q[i].price=short_wave3[i];assert(!tb_elliott_evaluate(q,1100,1200,&bad));
}

static void decomposition_contracts(void){
 tb_confirmed_pivot p[8];tb_elliott_hypothesis out[TB_ELLIOTT_MAX_HYPOTHESES];size_t count=0;
 canonical(p,1,1.,0.);
 assert(tb_elliott_decompose(p,6,1100,1200,0,1e-12,out,TB_ELLIOTT_MAX_HYPOTHESES,&count)&&count==1);
 for(unsigned i=0;i<6;i++)assert(out[0].indices[i]==i);
 tb_elliott_hypothesis dummy;size_t required=99;
 assert(!tb_elliott_decompose(p,6,1100,1200,0,1e-12,&dummy,0,&required)&&required==1);
 assert(tb_elliott_decompose(p,6,1100,1200,0,1e-12,&dummy,1,&required)&&required==1);

 const double noise[8]={190.,195.,200.,210.,208.,224.,220.8,232.8};
 for(unsigned i=0;i<8;i++)p[i]=(tb_confirmed_pivot){.price=noise[i],.at=1000u+i*10u,.confirmed_at=1005u+i*10u,.polarity=i&1?1:-1};
 assert(tb_elliott_decompose(p,8,1200,1300,2,1e-12,out,TB_ELLIOTT_MAX_HYPOTHESES,&count)&&count>0);
 unsigned found=0;
 for(size_t i=0;i<count;i++){
  for(size_t j=i+1;j<count;j++)assert(!tb_elliott_equivalent(&out[i].geometry,&out[j].geometry,1e-12));
  int wanted=1;for(unsigned j=0;j<6;j++)if(out[i].indices[j]!=j+2)wanted=0;
  if(wanted)found=1;
 }
 assert(found);

 /* Two raw pivot selections describe the same geometry; keep the first. */
 const double duplicate[8]={200.,195.,200.,210.,208.,224.,220.8,232.8};
 for(unsigned i=0;i<8;i++)p[i]=(tb_confirmed_pivot){.price=duplicate[i],.at=1000u+i*10u,.confirmed_at=1005u+i*10u,.polarity=i&1?1:-1};
 assert(tb_elliott_decompose(p,8,1200,1300,2,1e-12,out,TB_ELLIOTT_MAX_HYPOTHESES,&count)&&count==1);
 const size_t first[6]={0,3,4,5,6,7};for(unsigned i=0;i<6;i++)assert(out[0].indices[i]==first[i]);

 /* Histories longer than the 16-pivot working window are accepted. */
 tb_confirmed_pivot long_history[65];
 for(unsigned i=0;i<49;i++)long_history[i]=(tb_confirmed_pivot){.price=100.+(double)(i&1),.at=1000u+i,.confirmed_at=1001u+i,.polarity=i&1?1:-1};
 for(unsigned i=0;i<8;i++)long_history[49+i]=(tb_confirmed_pivot){.price=duplicate[i],.at=2000u+i*10u,.confirmed_at=2005u+i*10u,.polarity=i&1?1:-1};
 for(unsigned i=0;i<8;i++)long_history[57+i]=(tb_confirmed_pivot){.price=100.+(double)(i&1),.at=3000u+i*10u,.confirmed_at=3005u+i*10u,.polarity=i&1?1:-1};
 assert(tb_elliott_decompose(long_history,65,4000,5000,2,1e-12,out,TB_ELLIOTT_MAX_HYPOTHESES,&count)&&count==1);
 assert(out[0].indices[0]==49&&out[0].indices[1]==52&&out[0].indices[5]==56);

 assert(!tb_elliott_decompose(p,8,1200,1300,3,1e-12,out,16,&count)&&count==0);
 assert(!tb_elliott_decompose(p,8,1200,1300,2,-.01,out,16,&count));
 assert(!tb_elliott_decompose(p,8,1200,1300,2,.251,out,16,&count));
 assert(!tb_elliott_decompose(p,8,1300,1300,2,1e-12,out,16,&count));
 assert(!tb_elliott_decompose(p,5,1200,1300,2,1e-12,out,16,&count));
 assert(!tb_elliott_decompose(NULL,6,1100,1200,0,1e-12,out,16,&count));
 assert(!tb_elliott_decompose(p,8,1200,1300,2,1e-12,out,16,NULL));

 canonical(p,1,1.,0.);p[3].price=205.;assert(!tb_elliott_decompose(p,6,1100,1200,0,1e-12,out,16,&count)&&count==0);
 canonical(p,1,1.,0.);p[2].confirmed_at=1201;assert(!tb_elliott_decompose(p,6,1100,1200,0,1e-12,out,16,&count));
}

int main(void){
 evaluate_contracts();decomposition_contracts();
 puts("M02.5 Elliott wave PASS: causal confirmations, impulse geometry, bounded decomposition and deterministic dedup");return 0;
}
