#ifndef TB_MATH_EXPERTS_H
#define TB_MATH_EXPERTS_H
#include "trading_bot/ratio_wire.h"
#define TB_ME_ABI 1u
#define TB_ME_NUMERIC 2232u
#define TB_ME_INPUT 2562u
#define TB_ME_HORIZONS 4u
#define TB_ME_OUTPUT 16u
#define TB_ME_EXPERTS 8u
#define TB_ME_WEIGHTS 168240u
/* All experts see identical normalized full observation + 330 mask bits.
 * Six affine layers: 2562-64-32-32-16-16-16. First two perception, next
 * four reasoning. Output-major rows, bias last. Research widths only. */
enum {TB_ME_TREND,TB_ME_MOMENTUM,TB_ME_VOLATILITY,TB_ME_FIBONACCI,
 TB_ME_CANDLES,TB_ME_WAVE,TB_ME_CONFLUENCE,TB_ME_EXCURSION};
extern const unsigned tb_me_horizons[TB_ME_HORIZONS];
typedef struct {const double *mean,*scale;size_t n;uint64_t fit_end;unsigned abi;} tb_me_normalizer;
typedef struct {const double *weights;size_t n;unsigned method,abi;uint64_t generation,fit_end;} tb_me_model;
typedef struct {tb_me_normalizer normalizer;tb_me_model model[TB_ME_EXPERTS];uint64_t generation;uint64_t required[TB_FRAMES];} tb_me_bank;
typedef struct {double v[TB_ME_OUTPUT];uint32_t valid;} tb_me_output;
typedef struct {uint64_t origin,generation;unsigned abi;tb_me_output expert[TB_ME_EXPERTS];} tb_me_result;
/* Immutable caller-owned buffers; no aliasing or concurrent mutation. This
 * is development inference only, not authenticated model activation. */
int tb_me_prepare(const tb_ratio_packet *p,const tb_me_normalizer *norm,const uint64_t required[TB_FRAMES],double out[TB_ME_INPUT]);
/* Whole bank succeeds or clears output. No proposal, risk sizing or trading. */
int tb_me_infer(const tb_me_bank *bank,const tb_ratio_packet *p,tb_me_result *out);
#endif
