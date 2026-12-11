#include "wave.h"
#include <assert.h>
#include <stdio.h>
int main(void){
 a4w_state s,p;assert(a4w_init(&s,0,1));s.x[1]=2;s.x[2]=.5;assert(a4w_predict(&s,4,.01,&p));assert(fabs(p.x[0]-12)<1e-12&&fabs(p.x[1]-4)<1e-12);
 assert(a4w_init(&s,0,1));double e[2];for(int t=1;t<=300;t++){double y=.0005*t*t+sin(t*.7)*.001;assert(a4w_update(&s,y,1,1e-9,1e-5));assert(a4w_valid(&s));}assert(fabs(s.x[2]-.001)<.0002);assert(a4w_evidence(&s,e)&&e[0]>0&&e[1]>0);
 int reverse=0;for(int t=1;t<=300;t++){double y=45+.3*t-.001*t*t;assert(a4w_update(&s,y,1,1e-9,1e-5));if(!reverse&&s.x[1]<0)reverse=t;}assert(reverse>=140&&reverse<=180);assert(s.x[2]<0);
 a4w_state save=s;assert(!a4w_update(&s,NAN,1,1,1));assert(!memcmp(&s,&save,sizeof s));assert(!a4w_predict(&s,0,1,&p));
 a4w_bank b={0};double q[5]={1e-9,1e-9,1e-9,1e-9,1e-9},r[5]={1e-5,1e-5,1e-5,1e-5,1e-5};unsigned counts[5]={0};for(uint64_t t=1;t<=120;t++){assert(a4w_feed(&b,t,.001*t,q,r));for(int i=0;i<5;i++)if(b.updated&(1u<<i))counts[i]++;}for(int i=0;i<5;i++)assert(counts[i]==120/a4w_minutes[i]);assert(b.ready==31);assert(a4w_feed(&b,122,.122,q,r));assert(b.ready==1);assert(!a4w_feed(&b,122,.122,q,r));for(uint64_t t=123;t<=240;t++)assert(a4w_feed(&b,t,.001*t,q,r));assert(b.ready==31);
 printf("wave tests PASS; synthetic reversal velocity crosses zero at minute %d (truth 150); timeframe updates %u/%u/%u/%u/%u\n",reverse,counts[0],counts[1],counts[2],counts[3],counts[4]);return 0;
}
