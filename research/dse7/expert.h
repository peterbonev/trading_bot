#ifndef DSE7_EXPERT_H
#define DSE7_EXPERT_H
#include <stddef.h>
#define DSE7_FEATURES 124u
#define DSE7_CELLS 128u
#define DSE7_OUTPUTS 129u
/* Research-only: flat FP32 parameters in documented order, no execution authority.
 * Output is applicability sigmoid then row-major direction/horizon/stop/target utility.
 * No native HF-X ABI claim. No aliasing. */
size_t dse7_parameter_count(unsigned width);
int dse7_predict(const float *params,size_t count,unsigned width,const float *features,size_t n,float *out,size_t cap);
#endif
