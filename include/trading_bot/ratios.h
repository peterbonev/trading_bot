#ifndef TB_RATIOS_H
#define TB_RATIOS_H
#include "trading_bot/observation.h"
#define TB_RATIO_VERSION 1u
#define TB_RATIO_WIDTH 55u
/* Fixed field order, one validity bit per value. Missing is mask=0,value=0.
 * Frame order M1,M5,M15,M30,H1,H4. No asset ID, side or trade outcome. */
enum {
 TB_R_AGE=0,TB_R_CURRENT,TB_R_ATR,TB_R_BB_WIDTH,TB_R_BB_Z,TB_R_BB_LOW,TB_R_BB_HIGH,
 TB_R_MACD,TB_R_RSI,TB_R_ROC,TB_R_ADX,TB_R_REGIME,TB_R_DI,TB_R_MOMENTUM,
 TB_R_PIVOT=16,TB_R_MA=23,TB_R_MA_PAIR=27,TB_R_CROSS=33,TB_R_PATTERN=39,
 TB_R_BODY=48,TB_R_UPPER,TB_R_LOWER,TB_R_RANGE,TB_R_VELOCITY,TB_R_ACCEL,TB_R_VOL_CHANGE
};
typedef struct {uint64_t mask;double v[TB_RATIO_WIDTH];} tb_ratio_frame;
typedef struct {uint64_t origin;unsigned version;tb_ratio_frame frame[TB_FRAMES];tb_observation trailing;} tb_ratio_packet;
/* The caller supplies one causal indicator book and its same-origin H4 rolling
 * observation. This encoder checks structural validity, not provenance.
 * All six frames must be present; individual unavailable methods are masked.
 * min_contiguous >= 50, passed consistently in training and inference. */
int tb_ratio_encode(const tb_indicator_book *book,const tb_observation *trailing,unsigned min_contiguous,tb_ratio_packet *out);
#endif
