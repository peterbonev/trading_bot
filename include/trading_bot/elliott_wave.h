#ifndef TB_ELLIOTT_WAVE_H
#define TB_ELLIOTT_WAVE_H
#include <stddef.h>
#include <stdint.h>

/* M02 causal Elliott impulse research kernel. No order or execution authority. */
#define TB_ELLIOTT_ABI 1u
#define TB_ELLIOTT_WINDOW 16u
#define TB_ELLIOTT_MAX_SKIP 2u
#define TB_ELLIOTT_MAX_HYPOTHESES 729u

typedef struct {
 double price;
 uint64_t at;
 uint64_t confirmed_at;
 int polarity; /* +1 confirmed high, -1 confirmed low */
} tb_confirmed_pivot;

typedef struct {
 int direction;
 double ratio[4]; /* W2/W1, W3/W1, W4/W3, W5/W1 */
 uint64_t valid_from,valid_until;
} tb_elliott_match;

typedef struct {
 tb_elliott_match geometry;
 size_t indices[6];
} tb_elliott_hypothesis;

/* All six pivots must be confirmed by asof. Validity begins when the final
 * selected pivot was confirmed and remains active while valid_until > asof. */
int tb_elliott_evaluate(const tb_confirmed_pivot points[6],uint64_t asof,uint64_t valid_until,tb_elliott_match *out);
int tb_elliott_equivalent(const tb_elliott_match *a,const tb_elliott_match *b,double ratio_tolerance);

/* Deterministic decomposition over the last min(n,16) pivots. max_skip<=2,
 * dedup_tolerance in [0,.25]. Returns 1 and copies hypotheses only when all
 * unique hypotheses fit cap. Otherwise sets required count and leaves out
 * unchanged. */
int tb_elliott_decompose(const tb_confirmed_pivot *pivots,size_t n,uint64_t asof,uint64_t valid_until,unsigned max_skip,double dedup_tolerance,tb_elliott_hypothesis *out,size_t cap,size_t *required);
#endif
