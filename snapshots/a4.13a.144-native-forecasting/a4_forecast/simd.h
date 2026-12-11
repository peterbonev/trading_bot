#ifndef A4_SIMD_H
#define A4_SIMD_H
#include "training.h"
#if (defined(__x86_64__) || defined(__i386__)) && (defined(__GNUC__) || defined(__clang__))
#include <immintrin.h>
#define A4S_X86 1
static inline int a4s_avx2(void){return __builtin_cpu_supports("avx2")!=0;}
#else
#define A4S_X86 0
static inline int a4s_avx2(void){return 0;}
#endif
/* Offline only. Caller owns disjoint row ranges and output buffers; no locks,
 * shared accumulators or allocation. Compile without fast-math or FMA contraction. */
static inline int a4s_normalize_scalar(const double *x,const double *mean,const double *sd,size_t n,double *out){
 for(size_t j=0;j<n;j++){double v=(x[j]-mean[j])/sd[j];if(!isfinite(v))return 0;out[j]=v;}return 1;
}
#if A4S_X86
__attribute__((target("avx2"))) static inline int a4s_normalize_avx(const double *x,const double *mean,const double *sd,size_t n,double *out){
 size_t j=0;for(;n-j>=4;j+=4){__m256d v=_mm256_div_pd(_mm256_sub_pd(_mm256_loadu_pd(x+j),_mm256_loadu_pd(mean+j)),_mm256_loadu_pd(sd+j));_mm256_storeu_pd(out+j,v);for(size_t k=0;k<4;k++)if(!isfinite(out[j+k]))return 0;}
 return a4s_normalize_scalar(x+j,mean+j,sd+j,n-j,out+j);
}
#endif
/* Normalize all valid rows; masked rows stay zero. Reject noncanonical mask.
 * No output committed on failure. Parameters frozen by training caller. */
static inline int a4s_tensor(const a4t_tensor *x,const double mean[6],const double sd[6],int simd,a4t_tensor *out){
 if(!x||!mean||!sd||!out||!x->origin||x->origin%60||(simd!=0&&simd!=1))return 0;
 for(int k=0;k<6;k++)if(!isfinite(mean[k])||!isfinite(sd[k])||sd[k]<=0)return 0;
 a4t_tensor z={0};z.origin=x->origin;
 for(int f=0;f<5;f++)for(unsigned j=0;j<60;j++){
  unsigned valid=j<60/a4t_minutes[f];if(x->mask[f][j]!=valid)return 0;
  if(!valid)continue;
  for(int k=0;k<6;k++)if(!isfinite(x->v[f][j][k]))return 0;
  int ok;
#if A4S_X86
  if(simd&&a4s_avx2())ok=a4s_normalize_avx(x->v[f][j],mean,sd,6,z.v[f][j]);else
#endif
  ok=a4s_normalize_scalar(x->v[f][j],mean,sd,6,z.v[f][j]);
  if(!ok)return 0;
  z.mask[f][j]=1;
 }*out=z;return 1;
}
/* SIMD reduction over candidate lanes, scalar tie resolution by stable ID.
 * All metadata checks are identical to the training reference. */
#if A4S_X86
__attribute__((target("avx2"))) static inline double a4s_max_avx(const double *v,size_t n){
 __m256d a=_mm256_setzero_pd();size_t i=0;for(;n-i>=4;i+=4)a=_mm256_max_pd(a,_mm256_loadu_pd(v+i));
 double q[4];_mm256_storeu_pd(q,a);double best=0;for(int j=0;j<4;j++)best=fmax(best,q[j]);for(;i<n;i++)best=fmax(best,v[i]);return best;
}
#endif
static inline int a4s_argmax(const a4t_candidate *c,size_t n,uint64_t origin,uint64_t fold_end,int simd,unsigned *label,double *net){
 if(!c||!label||!net||!n||n>A4T_CANDIDATES||!origin||fold_end<=origin||(simd!=0&&simd!=1))return 0;
 if(!simd||!a4s_avx2())return a4t_argmax(c,n,origin,fold_end,label,net);
#if A4S_X86
 uint64_t seen=0;double v[A4T_CANDIDATES]={0};for(size_t i=0;i<n;i++){a4t_candidate a=c[i];if(!a.id||a.id>=64||(seen&(UINT64_C(1)<<a.id))||a.eligible>1||a.origin!=origin)return 0;seen|=UINT64_C(1)<<a.id;if(!a.eligible)continue;if(a.end<=origin||a.end>fold_end||!isfinite(a.net)||!isfinite(a.margin)||a.margin<0||a.margin>.35)return 0;v[i]=a.net;}
 double gain=a4s_max_avx(v,n);unsigned best=0;if(gain>0)for(size_t i=0;i<n;i++)if(v[i]==gain&&(!best||c[i].id<best))best=c[i].id;
 *label=best;*net=gain;return 1;
#else
 return a4t_argmax(c,n,origin,fold_end,label,net);
#endif
}
typedef struct {const a4t_candidate *c;size_t n;uint64_t origin,fold_end;} a4s_row;
typedef struct {unsigned label;double net;int ok;} a4s_result;
/* Half-open slice [begin,end), independent jobs; caller ensures bounds and
 * non-overlapping outputs. Rejected rows have explicit ok=0, zero result. */
static inline void a4s_batch(const a4s_row *rows,a4s_result *out,size_t begin,size_t end,int simd){
 for(size_t i=begin;i<end;i++){a4s_result z={0};z.ok=a4s_argmax(rows[i].c,rows[i].n,rows[i].origin,rows[i].fold_end,simd,&z.label,&z.net);out[i]=z;}
}
#endif
