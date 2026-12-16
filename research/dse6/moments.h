#ifndef DSE6_MOMENTS_H
#define DSE6_MOMENTS_H
#include <stddef.h>
#define DSE6_ACTIONS 14u
#define DSE6_HORIZONS 3u
#define DSE6_CELLS (DSE6_ACTIONS*DSE6_HORIZONS)
#define DSE6_TRADE_CELLS ((DSE6_ACTIONS-1u)*DSE6_HORIZONS)
typedef struct { double probability, positive, negative, tail; } dse6_moments;
typedef struct { double expected, tail; } dse6_utility;
/* Experimental layout: row-major [action][horizon], action 0 = HOLD.
 * Positive/negative are unconditional nonnegative payoff moments in net units.
 * Does not calibrate predictions or select an executable order. No native HF-X ABI claim.
 * Invalid input zeros output when output pointer and capacity are valid.
 * Buffers must not alias. */
int dse6_expand(const dse6_moments *in, size_t n, dse6_utility *out, size_t capacity);
#endif
