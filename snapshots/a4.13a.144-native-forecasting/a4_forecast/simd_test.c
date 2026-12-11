#include "simd.h"
#include <assert.h>
#include <stdio.h>
#include <pthread.h>
#define N 4096
static a4t_candidate candidates[N][63];static a4s_row rows[N];static a4s_result scalar[N],vector[N],parallel[N];
static unsigned seed=17;static unsigned rnd(void){seed=1664525u*seed+1013904223u;return seed;}
typedef struct {size_t a,b;} slice;
static void *worker(void *p){slice s=*(slice*)p;a4s_batch(rows,parallel,s.a,s.b,1);return NULL;}
int main(void){
 a4t_bar b[61];for(int i=0;i<61;i++){double c=100*exp(i*.0001);b[i]=(a4t_bar){120+(unsigned)i,c,c,c,c};}
 a4t_tensor x,y,z;assert(a4t_build(b,&x));double m[6]={1,2,3,4,5,6},s[6]={2,3,4,5,6,7};assert(a4s_tensor(&x,m,s,0,&y));assert(a4s_tensor(&x,m,s,1,&z));assert(!memcmp(y.v,z.v,sizeof y.v)&&!memcmp(y.mask,z.mask,sizeof y.mask));x.mask[4][1]=1;assert(!a4s_tensor(&x,m,s,1,&z));x.mask[4][1]=0;s[0]=0;assert(!a4s_tensor(&x,m,s,1,&z));
 for(size_t i=0;i<N;i++){size_t n=1+i%63;rows[i]=(a4s_row){candidates[i],n,100,160};for(size_t j=0;j<n;j++)candidates[i][j]=(a4t_candidate){(unsigned)(63-j),rnd()%2,100,130,(double)((int)(rnd()%21)-10),.35};if(i%17==0)candidates[i][0].origin=99;if(i%19==0)candidates[i][0].eligible=2;if(i%23==0){candidates[i][0].eligible=1;candidates[i][0].net=NAN;}if(i%29==0&&n>1)candidates[i][1].id=candidates[i][0].id;}
 a4s_batch(rows,scalar,0,N,0);a4s_batch(rows,vector,0,N,1);pthread_t th[4];slice sl[4];for(size_t j=0;j<4;j++){sl[j]=(slice){j*N/4,(j+1)*N/4};assert(!pthread_create(th+j,NULL,worker,sl+j));}for(int j=0;j<4;j++)assert(!pthread_join(th[j],NULL));size_t rejected=0;for(size_t i=0;i<N;i++){assert(scalar[i].ok==vector[i].ok&&scalar[i].label==vector[i].label&&scalar[i].net==vector[i].net);assert(scalar[i].ok==parallel[i].ok&&scalar[i].label==parallel[i].label&&scalar[i].net==parallel[i].net);rejected+=!scalar[i].ok;}
 a4t_candidate tie[]={{9,1,100,130,2,.35},{1,1,100,130,2,.35},{3,0,100,0,NAN,0},{2,1,100,130,-1,.1}};unsigned label;double net;assert(a4s_argmax(tie,4,100,160,1,&label,&net)&&label==1&&net==2);tie[0].net=tie[1].net=-1;assert(a4s_argmax(tie,4,100,160,1,&label,&net)&&label==0&&net==0);
 printf("SIMD checks PASS: AVX2=%d rows=%d rejected=%zu workers=4 tensor=79x6\n",a4s_avx2(),N,rejected);return 0;
}
