#define _POSIX_C_SOURCE 200809L
#include "simd_infer.h"
#include <assert.h>
#include <stdio.h>
#include <time.h>
static double w[A4N_PARAMS],f[474];static a4n_model models[24];static a4s_job jobs[24];static volatile double sink;
static uint32_t rng=123;static double next(void){rng=rng*1664525u+1013904223u;return ((double)(rng>>8)/16777216.0-.5)*.2;}
static double now(void){struct timespec t;assert(!clock_gettime(CLOCK_MONOTONIC,&t));return t.tv_sec+1e-9*t.tv_nsec;}
int main(void){
 for(size_t i=0;i<A4N_PARAMS;i++)w[i]=next();for(size_t i=0;i<474;i++)f[i]=next()*10;
 for(unsigned i=0;i<24;i++){a4n_key k={i/6,(i/2)%3,i%2,15,1};models[i]=(a4n_model){w,A4N_PARAMS,i,60,1};jobs[i]=(a4s_job){.m=models+i,.k=k,.origin=120,.f=f};}
 double err=0;for(unsigned r=0;r<100;r++){for(size_t i=0;i<474;i++)f[i]=next()*10;for(unsigned i=0;i<24;i++){a4n_prediction a,b;assert(a4n_infer(models+i,jobs[i].k,120,f,474,&a));assert(a4s_infer(models+i,jobs[i].k,120,f,474,1,&b));err=fmax(err,fmax(fabs(a.p-b.p),fabs(a.net-b.net)));assert(fabs(a.p-b.p)<1e-12&&fabs(a.net-b.net)<1e-12);}}
 assert(a4s_batch(jobs,24,4,1));for(unsigned i=0;i<24;i++){a4n_prediction p;assert(jobs[i].ok&&a4n_infer(models+i,jobs[i].k,120,f,474,&p));assert(fabs(p.p-jobs[i].out.p)<1e-12&&fabs(p.net-jobs[i].out.net)<1e-12);}
 a4n_prediction p;f[0]=NAN;assert(!a4s_infer(models,jobs[0].k,120,f,474,1,&p));f[0]=0;w[0]=INFINITY;assert(!a4s_infer(models,jobs[0].k,120,f,474,1,&p));w[0]=0;
 double a=now();for(unsigned i=0;i<20000;i++){assert(a4n_infer(models,jobs[0].k,120,f,474,&p));sink=p.p;}double b=now();for(unsigned i=0;i<20000;i++){assert(a4s_infer(models,jobs[0].k,120,f,474,1,&p));sink=p.p;}double c=now();printf("A159 PASS avx2=%d max_error=%.3g scalar=%.3f us vector=%.3f us speedup=%.2fx\n",a4s_available(),err,(b-a)*50,(c-b)*50,(b-a)/(c-b));
}
