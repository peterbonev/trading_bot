#ifndef DSE5_TEMPORAL_H
#define DSE5_TEMPORAL_H
#include "guard.h"
#include <stdint.h>
#define DSE5_WINDOW 9u
#define DSE5_SCALES 3u
typedef struct {
    uint64_t origin, generation;
    double agreement, reliability, direction[DSE5_SCALES];
} dse5_frame;
typedef struct {
    uint64_t origin, generation, valid_until;
    observation current;
    dse5_frame history[DSE5_WINDOW];
} dse5_evidence;
typedef enum { DSE5_BASE=0, DSE5_INVALID_EVIDENCE, DSE5_EXPIRED, DSE5_DEGRADATION } dse5_reason;
typedef struct { decision base; action selected; dse5_reason why; unsigned degraded; } dse5_result;
/* Observation origins are consecutive logical observation IDs, not wall-clock seconds.
 * No model training or broker authority. Caller authenticates origin, generation and clock.
 * Does not replace DSE4 protections. */
dse5_result dse5_guard(const dse5_evidence *e, uint64_t expected_origin, uint64_t expected_generation, uint64_t now);
#endif
