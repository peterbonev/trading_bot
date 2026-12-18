#ifndef DSE17_H
#define DSE17_H
#include "dse16.h"
#include "symmetric.h"
/* Prepared-feature ABI only: not a candle/calendar/TB_ME2 decoder.
 * Raw vector, mean, scale and output must not alias. 330 binary validity flags.
 * All-ones flags are required to authorize an entry because missing-feature
 * patterns have not yet been trained or qualified. */
int dse17_normalize(const float *raw,size_t n,const float *mu,const float *sd,size_t nn,double *out,size_t cap);
dse16_reason dse17_raw_evaluate(const double *bank,size_t count,const float *raw,size_t n,const float *mu,const float *sd,size_t nn,const double *t,size_t nt,unsigned side,double floor);
permit dse17_raw_prepare(const guard *g,intent action,bool valid,const double *bank,size_t count,const float *raw,size_t n,const float *mu,const float *sd,size_t nn,const double *t,size_t nt,unsigned side,double floor);
#endif
