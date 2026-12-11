#ifndef TB_RATIO_WIRE_H
#define TB_RATIO_WIRE_H
#include "trading_bot/ratios.h"
#define TB_RATIO_SCHEMA UINT64_C(0x315441525442)
#define TB_RATIO_WIRE_BYTES (48u+TB_FRAMES*(8u+8u*TB_RATIO_WIDTH)+8u*TB_OBS_FEATURES)
/* Little-endian binary64; positive zero canonical; no asset, address or outcome.
 * Input/output must not alias. Failure leaves output unchanged. */
int tb_ratio_pack(const tb_ratio_packet *p,unsigned char *out,size_t n);
int tb_ratio_unpack(const unsigned char *in,size_t n,tb_ratio_packet *out);
#endif
