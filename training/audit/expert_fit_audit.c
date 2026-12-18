/* A169A structural diagnostic, not a market backtest or a regression requirement. */
#include "trading_bot/observation.h"
#include "model_gate.h"
#include "replay_builder.h"
#include <assert.h>
#include <stdio.h>
static tb_observer obs[2];
static void input(const tb_observer *o,a4t_tensor *t,double f[474]){
 tb_bar b[61];a4t_bar a[61];assert(tb_observer_bars(o,60,b,61));
 for(unsigned i=0;i<61;i++)a[i]=(a4t_bar){b[i].t,b[i].o,b[i].h,b[i].l,b[i].c};
 assert(a4t_build(a,t)&&a4g_flat(t,f));
}
int main(void){
 unsigned eligible=0,blocked=0;
 for(unsigned i=0;i<4;i++)for(unsigned v=0;v<3;v++)for(unsigned s=0;s<2;s++){
  a4n_key k={i,v,s,15,1};assert(a4n_key_ok(k));if(i<2&&v!=2)blocked++;else eligible++;
 }
 assert(eligible==16&&blocked==8);printf("policy eligible=%u blocked=%u total=%u\n",eligible,blocked,A4N_EXPERTS);
 for(uint64_t t=1;t<=14400;t++)for(unsigned j=0;j<2;j++){
  double c=t>=14340?100+.001*(t-14340):100+(j?1:-1)*20*(1-(double)t/14340);
  assert(tb_observer_push(&obs[j],(tb_bar){t,c,c+.02,c-.02,c},t));
 }
 a4t_tensor a,b;double fa[474],fb[474];input(obs,&a,fa);input(obs+1,&b,fb);assert(!memcmp(fa,fb,sizeof fa));
 tb_indicators h4a,h4b;assert(tb_indicator_snapshot(&obs[0].indicators,5,&h4a)&&tb_indicator_snapshot(&obs[1].indicators,5,&h4b));assert(h4a.regime==1&&h4b.regime==-1);
 tb_observation wa,wb;assert(tb_observer_features(obs,240,&wa)&&tb_observer_features(obs+1,240,&wb));assert(memcmp(wa.v,wb.v,sizeof wa.v));
 a4n_key k={0,2,0,15,1};unsigned char ka[32],kb[32];assert(a4g_fingerprint(k,fa,ka)&&a4g_fingerprint(k,fb,kb)&&!memcmp(ka,kb,32));
 printf("H1 collision: 474/474 equal; same key fingerprint; H4 regimes=%d,%d; H4 windows differ\n",h4a.regime,h4b.regime);
 a4r_tick q[]={{14400*60000ULL,1,100,100.01},{14415*60000ULL,1,100.10,100.11}};
 a4r_plan p={1,1,99,101,.10,20,1,0};a4t_candidate r1,r2,r3;
 assert(a4r_path(q,2,14400,15,15*60000ULL));assert(a4r_outcome(q,2,&p,0,14400,&r1));p.margin=.35;assert(a4r_outcome(q,2,&p,0,14400,&r2));assert(fabs(r2.net-3.5*r1.net)<1e-14);p.fee_bps=12;assert(a4r_outcome(q,2,&p,0,14400,&r3));assert(r1.net>0&&r3.net<0);
 printf("same key/features/action: net at 10%% margin, 1bp fee=%.9f; 35%% margin, 1bp fee=%.9f; 35%% margin, 12bp fee=%.9f\n",r1.net,r2.net,r3.net);
 printf("A169A structural audit PASS: observed input insufficiency; not a model-quality pass\n");return 0;
}
