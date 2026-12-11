#ifndef A4_SIMD_INFER_H
#define A4_SIMD_INFER_H
#include "nn_router.h"
#include <pthread.h>
#if (defined(__x86_64__) || defined(__i386__)) && (defined(__GNUC__) || defined(__clang__))
#include <immintrin.h>
#define A4S_X86 1
#else
#define A4S_X86 0
#endif
static inline double a4s_scalar(const double *x,const double *w,unsigned n){double v=0;for(unsigned i=0;i<n;i++)v+=x[i]*w[i];return v+w[n];}
#if A4S_X86
__attribute__((target("avx2"))) static double a4s_avx2(const double *x,const double *w,unsigned n){
 __m256d a=_mm256_setzero_pd();unsigned i=0;for(;i+4<=n;i+=4)a=_mm256_add_pd(a,_mm256_mul_pd(_mm256_loadu_pd(x+i),_mm256_loadu_pd(w+i)));double z[4];_mm256_storeu_pd(z,a);double v=(z[0]+z[1])+(z[2]+z[3]);for(;i<n;i++)v+=x[i]*w[i];return v+w[n];
}
#endif
static inline int a4s_available(void){
#if A4S_X86
 return !!__builtin_cpu_supports("avx2");
#else
 return 0;
#endif
}
static inline int a4s_infer(const a4n_model *m,a4n_key k,uint64_t origin,const double *features,size_t n,int vector,a4n_prediction *out){
 if(!vector||!a4s_available())return a4n_infer(m,k,origin,features,n,out);
#if A4S_X86
 if(!m||!features||!out||!a4n_key_ok(k)||!origin||origin%60||n!=474||m->verified!=1||m->id!=a4n_id(k)||!m->fit_end||m->fit_end>=origin||!m->w||m->n!=a4n_count())return 0;
 double x[A4N_INPUT]={0},a[64],b[64];for(size_t i=0;i<n;i++){if(!isfinite(features[i]))return 0;x[i]=features[i];}unsigned h=k.horizon==5?0:k.horizon==15?1:k.horizon==30?2:3;x[474+h]=1;x[478+k.action-1]=1;
 const double *in=x,*w=m->w;for(unsigned l=0;l<6;l++){double *z=l%2?b:a;unsigned ni=a4n_dims[l],no=a4n_dims[l+1];for(unsigned j=0;j<no;j++){double v=a4s_avx2(in,w,ni);w+=ni+1;if(!isfinite(v))return 0;z[j]=l<5?fmax(0,v):v;}in=z;}
 double p=in[0]>=0?1/(1+exp(-in[0])):exp(in[0])/(1+exp(in[0]));*out=(a4n_prediction){p,in[1]};return 1;
#else
 return 0;
#endif
}
/* Independent immutable model/input references; one result slot per job.
 * Reference batch creates threads per call; replace with persistent workers. */
typedef struct {const a4n_model *m;a4n_key k;uint64_t origin;const double *f;a4n_prediction out;int ok;} a4s_job;
typedef struct {a4s_job *jobs;size_t begin,end;int vector;} a4s_slice;
static inline void *a4s_worker(void *arg){a4s_slice *s=arg;for(size_t i=s->begin;i<s->end;i++){a4s_job *j=s->jobs+i;j->ok=a4s_infer(j->m,j->k,j->origin,j->f,474,s->vector,&j->out);}return NULL;}
static inline int a4s_batch(a4s_job *jobs,size_t n,unsigned threads,int vector){if(!jobs||!n||n>24||!threads||threads>24)return 0;if(threads>n)threads=(unsigned)n;pthread_t p[24];a4s_slice s[24];unsigned made=0;for(unsigned i=0;i<threads;i++){s[i]=(a4s_slice){jobs,n*i/threads,n*(i+1)/threads,vector};if(pthread_create(p+i,NULL,a4s_worker,s+i))break;made++;}int ok=made==threads;for(unsigned i=0;i<made;i++)if(pthread_join(p[i],NULL))ok=0;return ok;}
#endif
