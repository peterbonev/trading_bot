#ifndef TB_STRATEGY_GEOMETRY_H
#define TB_STRATEGY_GEOMETRY_H
#include <stdint.h>

/* M02 mathematical geometry only. No order, sizing or execution authority. */
#define TB_STRATEGY_GEOMETRY_ABI 1u
#define TB_HARMONIC_PATTERNS 6u

enum tb_harmonic_pattern {
 TB_HP_GARTLEY=1u<<0,
 TB_HP_BAT=1u<<1,
 TB_HP_BUTTERFLY=1u<<2,
 TB_HP_CRAB=1u<<3,
 TB_HP_DEEP_CRAB=1u<<4,
 TB_HP_ALTERNATE_BAT=1u<<5
};

enum { TB_FIB_RETRACEMENT=1u, TB_FIB_EXTENSION=2u };

typedef struct {double price;uint64_t at;} tb_swing_point;
typedef struct {double lo,hi;} tb_harmonic_band;

typedef struct {
 unsigned kind;
 int direction;
 double ratio,level;
 uint64_t valid_from,valid_until;
} tb_fib_level;

typedef struct {
 unsigned pattern_mask;
 int direction;
 double ratio[4]; /* AB/XA, BC/AB, CD/BC, AD/XA */
 uint64_t valid_from,valid_until;
} tb_harmonic_match;

/* Retracement ratio is in [0,1] from terminus back toward origin.
 * Extension ratio is >=1 from origin through terminus. Validity starts at
 * the completed terminus/D point and requires valid_until after it. */
int tb_fib_retracement(const tb_swing_point *origin,const tb_swing_point *terminus,double ratio,uint64_t valid_until,tb_fib_level *out);
int tb_fib_extension(const tb_swing_point *origin,const tb_swing_point *terminus,double ratio,uint64_t valid_until,tb_fib_level *out);

/* Frozen XABCD ratio ranges copied from the qualified research ontology. */
int tb_harmonic_spec(unsigned pattern,tb_harmonic_band out[4]);
const char *tb_harmonic_name(unsigned pattern);

/* Five strictly increasing completed swing points X,A,B,C,D. Tolerance is a
 * relative band fraction in [0,0.25]. Returns all matching pattern bits. */
int tb_harmonic_evaluate(const tb_swing_point points[5],double tolerance,uint64_t valid_until,tb_harmonic_match *out);

/* Geometry equivalence compares pattern mask, direction and four ratios.
 * Absolute prices are normalized out; callers retain observation validity. */
int tb_harmonic_equivalent(const tb_harmonic_match *a,const tb_harmonic_match *b,double ratio_tolerance);
#endif
