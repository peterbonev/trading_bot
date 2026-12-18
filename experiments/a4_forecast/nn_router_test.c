#include "nn_router.h"
#include <assert.h>
#include <stdio.h>
static double w[A4N_PARAMS],f[474];
int main(void){
 assert(a4n_count()==A4N_PARAMS); unsigned seen=0;
 w[A4N_PARAMS-10]=4;w[A4N_PARAMS-1]=.003;
 a4n_router r={0};a4n_prediction p;
 for(unsigned i=0;i<4;i++)for(unsigned v=0;v<3;v++)for(unsigned s=0;s<2;s++){
  a4n_key k={i,v,s,15,1};unsigned id=a4n_id(k);assert(id<24&&!(seen&(1u<<id)));seen|=1u<<id;
  a4n_model m={w,A4N_PARAMS,id,60,1};a4n_evidence e={k,90,30,1,.90,.001};
  assert(a4n_infer(&m,k,120,f,474,&p)&&p.p>.98&&p.net==.003);
  assert(a4n_route(&r,&m,k,120,f,474,&e,.35)==A4N_ACCEPT);
  assert(a4n_route(&r,&m,k,120,f,474,&e,.350001)==A4N_REJECT);
  e.key.action=2;assert(a4n_route(&r,&m,k,120,f,474,&e,.1)==A4N_REJECT);e.key=k;
  e.asof=120;assert(a4n_route(&r,&m,k,120,f,474,&e,.1)==A4N_REJECT);e.asof=90;
  e.count=29;assert(a4n_route(&r,&m,k,120,f,474,&e,.1)==A4N_REJECT);e.count=30;
  m.verified=0;assert(!a4n_infer(&m,k,120,f,474,&p));m.verified=1;
  m.fit_end=120;assert(!a4n_infer(&m,k,120,f,474,&p));m.fit_end=60;
  f[473]=NAN;assert(!a4n_infer(&m,k,120,f,474,&p));f[473]=0;
 }
 assert(seen==0xffffff);
 a4n_key k={0,2,1,15,1};a4n_model m={w,A4N_PARAMS,a4n_id(k),60,1};a4n_evidence e={k,90,30,1,.97,.001};
 assert(a4n_route(&r,&m,k,120,f,474,&e,.1)==A4N_ACCEPT);
 assert(a4n_settle(&r,1,-1)==A4N_REJECT&&r.losses==1);
 assert(a4n_route(&r,&m,k,120,f,474,&e,.1)==A4N_REJECT);
 assert(a4n_settle(&r,1,-1)==A4N_REJECT&&r.losses==1);
 assert(a4n_settle(&r,2,1)==A4N_REJECT&&r.losses==0);
 assert(a4n_settle(&r,3,0)==A4N_REJECT&&r.losses==1);
 assert(a4n_settle(&r,4,-1)==A4N_REJECT&&r.losses==2);
 assert(a4n_settle(&r,5,-1)==A4N_FLATTEN&&r.halted);
 assert(a4n_route(&r,&m,k,120,f,474,&e,.1)==A4N_FLATTEN);
 assert(a4n_settle(&r,6,1)==A4N_FLATTEN&&r.losses==3);
 a4n_router q={0};assert(a4n_settle(&q,2,1)==A4N_FLATTEN&&q.halted);
 q=(a4n_router){0};assert(a4n_settle(&q,1,NAN)==A4N_FLATTEN&&q.halted);
 /* Verify nonzero signal traverses all six layers and horizon/action flags. */
 memset(w,0,sizeof w);size_t offset=0;
 for(unsigned l=0;l<6;l++){w[offset+(l==0?475:0)]=1;offset+=(a4n_dims[l]+1)*a4n_dims[l+1];}
 assert(a4n_infer(&m,k,120,f,474,&p)&&fabs(p.p-1/(1+exp(-1)))<1e-14);
 k.horizon=5;assert(a4n_infer(&m,k,120,f,474,&p)&&p.p==.5);
 w[0]=INFINITY;assert(!a4n_infer(&m,k,120,f,474,&p));
 puts("A4.13A.155 PASS: 24 expert IDs, six-layer propagation, threshold adaptation, safety latch and negative checks");return 0;
}
