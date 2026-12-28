#ifndef TRADING_BOT_OANDA_CANDLES_H
#define TRADING_BOT_OANDA_CANDLES_H

#include "trading_bot/bar.h"

/* Parse an OANDA candles JSON response into bars.
 * `symbol` is the broker-native instrument (e.g. "EUR_USD").
 * Complete and incomplete candles are both returned; check bar->complete.
 * Returns TB_BROKER_OK on success and writes *out_count. */
int tb_oanda_parse_candles(const char *json, size_t len,
                           tb_broker_id broker, const char *symbol,
                           tb_granularity gran,
                           tb_bar *out, size_t max, size_t *out_count);

/* Parse a single candle object spanning [start, end) within `json`. */
int tb_oanda_parse_candle_object(const char *json, size_t start, size_t end,
                                 tb_broker_id broker, const char *symbol,
                                 tb_granularity gran, tb_bar *out);

#endif
