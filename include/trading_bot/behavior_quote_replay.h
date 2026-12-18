#ifndef TB_BEHAVIOR_QUOTE_REPLAY_H
#define TB_BEHAVIOR_QUOTE_REPLAY_H
#include "trading_bot/quote.h"
enum {TB_QR_ACTIVE,TB_QR_CLOSED,TB_QR_UNRESOLVED};
enum {TB_QR_NONE,TB_QR_STOP,TB_QR_TARGET,TB_QR_HALT,TB_QR_DEADLINE,TB_QR_BAND,TB_QR_CONSULTANT,TB_QR_GAP,TB_QR_ACK_UNKNOWN,TB_QR_INCOMPLETE,TB_QR_NATIVE_ERROR};
enum {TB_QR_ACCEPT=1,TB_QR_REJECT,TB_QR_UNKNOWN};
typedef struct {uint64_t id,revision,opened_ms,deadline_ms;int side;double entry,sl,tp,qty;} tb_qr_position;
typedef struct {uint64_t session_id,session_end_ms,max_gap_ms;double tick,min_distance,round_trip_bps,adverse_exit_bps,amendment_bps;} tb_qr_policy;
typedef struct {tb_quote quote;uint64_t session_id,band_origin;double lower,upper;unsigned halted;} tb_qr_event;
typedef struct {unsigned status,reason;uint64_t close_ms,updates,rejected;double fill,cost_per_unit,net_bps,net_currency;} tb_qr_result;
typedef struct {tb_qr_position position;tb_qr_policy policy;tb_qr_event last;tb_qr_result result;uint64_t last_ms,last_sequence;unsigned ready,amended,sequence_mode;} tb_qr_state;
/* Caller authenticates source/session, reconciled entry and quote coverage.
 * Legacy API requires strictly increasing milliseconds; sequenced API
 * permits equal milliseconds with consecutive source-local stream ordinals.
 * First event must follow entry timestamp strictly. No interpolation. */
int tb_qr_begin(const tb_qr_position *p,const tb_qr_policy *k,tb_qr_state *out);
/* Existing SL/TP, halt, deadline, M1 band, then optional policy. Invalid
 * event leaves state unchanged; a missing coverage interval is unresolved. */
int tb_qr_step(tb_qr_state *s,const tb_qr_event *e);
/* First positive ordinal arbitrary; thereafter exactly +1. Cannot mix APIs. */
int tb_qr_step_seq(tb_qr_state *s,const tb_qr_event *e,uint64_t sequence);
/* Bind the exact reconciled entry quote ordinal before any exit event.
 * The next ordinal may have the same timestamp as the entry. */
int tb_qr_anchor(tb_qr_state *s,uint64_t entry_sequence);
/* Immediate atomic simulated response on the current quote. At most one
 * response per quote. No widened SL, no no-op, valid grid/geometry/TTL.
 * Action-specific constraints belong to the native proposal producer. */
int tb_qr_amend(tb_qr_state *s,uint64_t revision,uint64_t until,double sl,double tp,unsigned ack);
int tb_qr_close(tb_qr_state *s);
int tb_qr_unresolve(tb_qr_state *s,unsigned reason);
#endif
