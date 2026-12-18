#ifndef TB_DSE18_EVIDENCE_H
#define TB_DSE18_EVIDENCE_H
#include "trading_bot/calendar_observation.h"

/* DSE.18 causal evidence ABI. This module derives observable market state only;
 * it has no order authority and never clears the independent hard guard. */
#define TB_DSE18_EVIDENCE_ABI 1u
#define TB_DSE18_HISTORY 60u
#define TB_DSE18_SHORT_WINDOW 5u
#define TB_DSE18_LONG_WINDOW 30u
#define TB_DSE18_RECOVERY_RUNS 3u
#define TB_DSE18_PANEL_MAX 16u
#define TB_DSE18_FEATURES 48u
#define TB_DSE18_ESSENTIAL_FRAMES ((1u<<0)|(1u<<2)|(1u<<4)|(1u<<5))
#define TB_DSE18_COLLAPSE_THRESHOLD .55
#define TB_DSE18_CORROBORATION_THRESHOLD .55
#define TB_DSE18_CONTRADICTION_LIMIT .45
#define TB_DSE18_CALM_THRESHOLD .35

enum {
 TB_DSE18_F_COLLAPSE=0,       /* six frames: signal-collapse pressure */
 TB_DSE18_F_COHERENCE=6,      /* six frames: observable signal coherence */
 TB_DSE18_F_DIRECTION=12,     /* six frames: signed trend consensus */
 TB_DSE18_F_INSTABILITY=18,   /* six frames: bounded shock/vol expansion */
 TB_DSE18_F_COLLAPSE_MEAN=24,
 TB_DSE18_F_COLLAPSE_MIN,
 TB_DSE18_F_COLLAPSE_MAX,
 TB_DSE18_F_COLLAPSE_DISPERSION,
 TB_DSE18_F_ANCHOR_COLLAPSE,
 TB_DSE18_F_GUARD_COLLAPSE,
 TB_DSE18_F_CORROBORATION,
 TB_DSE18_F_CONTRADICTION,
 TB_DSE18_F_SHORT_MEAN,
 TB_DSE18_F_LONG_MEAN,
 TB_DSE18_F_PERSISTENCE,
 TB_DSE18_F_TRANSIENT_EXCESS,
 TB_DSE18_F_RECOVERY_SLOPE,
 TB_DSE18_F_RISK_STREAK,
 TB_DSE18_F_CALM_STREAK,
 TB_DSE18_F_RECOVERY_PROGRESS,
 TB_DSE18_F_AVAILABILITY,
 TB_DSE18_F_STALE_AGE,
 TB_DSE18_F_UNCERTAINTY,
 TB_DSE18_F_ESSENTIAL_MISSING,
 TB_DSE18_F_STALE,
 TB_DSE18_F_RECOVERY_CONFIRMED,
 TB_DSE18_F_CLOSURE_BREAK,
 TB_DSE18_F_MISSING_OPEN_RESET
};
_Static_assert(TB_DSE18_F_MISSING_OPEN_RESET+1u==TB_DSE18_FEATURES,"feature count");

typedef enum {
 TB_DSE18_UNKNOWN=0,TB_DSE18_CLEAR=1,TB_DSE18_TRANSIENT_STATE=2,
 TB_DSE18_PERSISTENT_STATE=3,TB_DSE18_RECOVERING=4
} tb_dse18_state;
enum {
 TB_DSE18_UNKNOWN_FRAME=1u<<0,
 TB_DSE18_UNKNOWN_ESSENTIAL=1u<<1,
 TB_DSE18_UNKNOWN_STALE=1u<<2,
 TB_DSE18_UNKNOWN_CONTRADICTION=1u<<3,
 TB_DSE18_UNKNOWN_CLOSURE=1u<<4,
 TB_DSE18_UNKNOWN_MISSING_OPEN=1u<<5,
 TB_DSE18_UNKNOWN_CONTINUITY=1u<<6
};

typedef struct {
 uint64_t origin,asof;
 uint64_t feature_mask,frame_valid_mask,frame_missing_mask;
 double v[TB_DSE18_FEATURES];
 unsigned evidence_ready,essential_missing,stale;
 unsigned transient,persistent,recovery_confirmed;
 unsigned closure_break,missing_open_reset,unknown_reason,risk_streak,calm_streak;
 tb_dse18_state state;
} tb_dse18_evidence;

typedef struct {uint64_t origin;double collapse;} tb_dse18_sample;
typedef struct {
 uint64_t last_origin,last_closures,last_resets,last_calendar_id,last_dependency_start;
 unsigned initialized,used,next;
 unsigned risk_streak,calm_streak,episode_active;
 tb_dse18_sample samples[TB_DSE18_HISTORY];
} tb_dse18_tracker;

typedef struct {
 unsigned available,n;
 double mean,maximum,dispersion,corroboration,contradiction,uncertainty;
} tb_dse18_panel;

/* Zero/serialize a tracker before first use; use one tracker per instrument.
 * A valid strictly newer packet for the same calendar is committed. Malformed,
 * duplicate, out-of-order, cross-calendar or non-monotonic cumulative counters
 * leave state/output unchanged. Stale, closed or reset evidence is UNKNOWN and
 * cannot advance persistence or recovery evidence. */
void tb_dse18_tracker_init(tb_dse18_tracker *tracker);
int tb_dse18_tracker_update(tb_dse18_tracker *tracker,const tb_cal_packet *packet,uint64_t asof,tb_dse18_evidence *out);

/* Common-orchestrator diagnostic over independently trained expert risks.
 * Missing experts contribute uncertainty; they are never imputed as calm. */
int tb_dse18_panel_evaluate(const double *risk,const unsigned char *valid,size_t n,tb_dse18_panel *out);
#endif
