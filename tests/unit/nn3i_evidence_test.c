#include "nn3i_evidence.h"
#include <assert.h>
#include <stdio.h>
int main(void){
 double x[]={0,0},w[]={1,2},far[]={0,.3};tb_i_policy p={2,3,3,600000,w,.2,.25,1,.85};
 tb_i_row q={1,2,3,15000000,0,0,x,0,0},r[12];tb_i_result z;
 for(size_t i=0;i<12;i++){uint64_t t=(i/4)*600000+(i%4)*100000+1000;r[i]=(tb_i_row){1,2,3,t,t+1000,1,x,5,7};}
 assert(tb_i_evidence(r,12,&q,&p,&z)&&z.state==TB_I_POSITIVE&&z.used==12&&z.blocks==3&&z.lower==5&&z.upper==7&&z.win==1);
 for(size_t i=0;i<12;i++){r[i].lo=-7;r[i].hi=-5;}
 assert(tb_i_evidence(r,12,&q,&p,&z)&&z.state==TB_I_NEGATIVE&&!tb_i_nn_allowed(1,z.state));
 for(size_t i=0;i<12;i++){r[i].lo=-5;r[i].hi=5;}
 assert(tb_i_evidence(r,12,&q,&p,&z)&&z.state==TB_I_UNRESOLVED&&tb_i_nn_allowed(1,z.state));
 q.x=far;assert(tb_i_evidence(r,12,&q,&p,&z)&&!z.used);q.x=x;
 assert(tb_i_evidence(r,8,&q,&p,&z)&&z.blocks==2&&z.state==0);
 r[1].origin=r[0].origin;assert(!tb_i_evidence(r,12,&q,&p,&z)&&z.state==0);r[1].origin=101000;
 q.scope=9;assert(tb_i_evidence(r,12,&q,&p,&z)&&!z.used);q.scope=1;
 for(size_t i=0;i<12;i++)r[i].train=0;
 assert(tb_i_evidence(r,12,&q,&p,&z)&&!z.used);
 for(size_t i=0;i<12;i++)r[i].train=1;
 for(size_t i=0;i<12;i++)r[i].settled=q.origin;
 assert(tb_i_evidence(r,12,&q,&p,&z)&&!z.used);
 double d,a,e,b;for(unsigned i=1;i<=2000;i++){double f[]={sin(i),cos(i)},g[]={sin(i/2.),cos(i/2.)};assert(tb_i_distance(f,g,w,2,&d,&a)&&tb_i_distance(g,f,w,2,&e,&b)&&d==e&&a==b&&d<=a+1e-12);}
 puts("2009 native fixture checks PASS");return 0;
}
