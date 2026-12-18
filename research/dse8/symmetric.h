#ifndef DSE8_SYMMETRIC_H
#define DSE8_SYMMETRIC_H
#include <stddef.h>
#define DSE8_INPUT 2580u
#define DSE8_OUTPUT 16u
#define DSE8_WEIGHTS 169392u
/* Research prepared feature ABI, not TB_ME2. Six output-major affine layers,
 * bias last, ReLU on the first five. Raw logits; no order authority.
 * Nonaliasing immutable buffers. Invalid input clears valid-size output. */
int dse8_forward(const double *weights,size_t count,const double *prepared,size_t n,double *out,size_t cap);
#endif
