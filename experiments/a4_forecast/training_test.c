#include "training.h"
#include <assert.h>
#include <stdio.h>
int main(void){
 a4t_bar b[61];for(int i=0;i<61;i++){double c=100*exp(i*.0001);b[i]=(a4t_bar){120+(unsigned)i,c,c,c,c};}
 a4t_tensor z;assert(a4t_build(b,&z)&&z.origin==180);unsigned count=0;
 for(int f=0;f<5;f++)for(int j=0;j<60;j++){if(z.mask[f][j]){count++;assert(fabs(z.v[f][j][0]-a4t_minutes[f])<1e-8);assert(fabs(z.v[f][j][5]-1)<1e-8);}else for(int k=0;k<6;k++)assert(z.v[f][j][k]==0);}
 assert(count==79);b[20].t++;assert(!a4t_build(b,&z));b[20].t--;
 uint64_t t[400];double r[400],copy[400];unsigned seed=7;double x=0;for(int i=0;i<400;i++){seed=1664525u*seed+1013904223u;x=.2+.5*x+((seed>>8)/16777216.-.5);r[i]=x;copy[i]=i<300?x:x+100;t[i]=i+1;}r[10]=copy[10]=NAN;
 a4t_arima m,k;assert(a4t_arima_fit(t,r,300,1,&m));assert(a4t_arima_fit(t,copy,300,1,&k));assert(m.pairs==297&&m.phi==k.phi&&m.intercept==k.intercept);assert(fabs(m.phi-.5)<.2);double p;assert(a4t_arima_forecast(&m,301,r[300],5,&p));assert(!a4t_arima_forecast(&m,300,r[299],5,&p));
 a4t_teachers s={0};s.origin=301;a4t_evidence e={0};e.origin=301;e.fit_end=300;e.width=1;e.value[0]=p;for(unsigned i=0;i<11;i++){e.id=i;assert(a4t_attach(&s,&e));assert(!a4t_attach(&s,&e));}assert(s.present==2047);e.fit_end=301;s.present=0;assert(!a4t_attach(&s,&e));e.fit_end=300;e.value[0]=NAN;assert(!a4t_attach(&s,&e));
 a4t_candidate a[]={{3,1,301,306,2,.2},{1,1,301,316,2,.35},{2,1,301,306,-4,.1},{4,0,301,0,NAN,0}};unsigned label;double gain;assert(a4t_argmax(a,4,301,316,&label,&gain)&&label==1&&gain==2);assert(!a4t_argmax(a,4,301,315,&label,&gain));a[1].margin=.36;assert(!a4t_argmax(a,4,301,316,&label,&gain));a[1].margin=.35;a[0].net=a[1].net=-1;assert(a4t_argmax(a,4,301,316,&label,&gain)&&label==0&&gain==0);
 printf("training contract PASS: %u valid tensor slots, %zu ARIMA pairs, 11 teacher IDs, abstain/tie/fold checks\n",count,m.pairs);return 0;
}
