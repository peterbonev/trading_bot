#include "shadow_bridge.h"
#include <assert.h>
#include <stdio.h>
static a4g_model m;static a4t_tensor t;static a4g_node n;
static int lookup(void *ctx,const unsigned char fp[32],a4g_node *out){(void)ctx;if(memcmp(fp,n.fp,32))return 0;*out=n;return 1;}
static a4b_snapshot fixture(int d){a4b_snapshot e={.at=240,.price=100};for(unsigned i=0;i<5;i++){a4b_frame *x=e.f+i;*x=(a4b_frame){.at=240,.count=50,.complete=1,.pivot_valid=1,.regime=d,.di=d,.r=2,.s=2,.close=100,.macd=d,.roc=d,.rsi=50,.adx=21,.momentum=d,.atr=1,.lower=96,.upper=104};x->levels[0]=100-1*d;x->levels[1]=100+2*d;}return e;}
int main(void){
 a4b_plan p;for(int d=-1;d<=1;d+=2){a4b_snapshot e=fixture(d);assert(a4b_direction(&e)==d&&a4b_geometry(&e,99.99,100.01,&p)&&p.direction==d&&p.shadow_only);e.f[2].macd=-d;assert(!a4b_direction(&e));}
 a4b_snapshot e=fixture(1);t.origin=240;for(unsigned f=0;f<5;f++)for(unsigned j=0;j<60/a4t_minutes[f];j++)t.mask[f][j]=1;
 a4n_key k={0,2,0,15,1};m.id=a4n_id(k);m.ready=1;m.fit_end=60;m.qualified_end=120;for(unsigned i=0;i<474;i++)m.scale[i]=1;m.w[A4N_PARAMS-10]=4;m.w[A4N_PARAMS-1]=.003;
 double raw[474];assert(a4g_flat(&t,raw)&&a4g_fingerprint(k,raw,n.fp));n.e=(a4n_evidence){k,180,30,1,.9,.001};a4n_router r={0};
 assert(a4b_shadow(&r,&m,k,&t,&e,240,99.99,100.01,60,.35,lookup,NULL,&p)==A4N_ACCEPT&&p.shadow_only);
 assert(a4b_shadow(&r,&m,k,&t,&e,241,99.99,100.01,60,.35,lookup,NULL,&p)==A4N_REJECT);
 k.regime=1;assert(a4b_shadow(&r,&m,k,&t,&e,240,99.99,100.01,60,.35,lookup,NULL,&p)==A4N_REJECT);k.regime=2;
 e.f[4].at=0;assert(a4b_shadow(&r,&m,k,&t,&e,240,99.99,100.01,60,.35,lookup,NULL,&p)==A4N_REJECT);e=fixture(1);
 r.halted=1;assert(a4b_shadow(&r,&m,k,&t,&e,240,99.99,100.01,60,.35,lookup,NULL,&p)==A4N_FLATTEN);
 puts("A160 PASS: R180 snapshot confluence, long/short geometry, shadow NN veto, clock and volatility gates");
}
