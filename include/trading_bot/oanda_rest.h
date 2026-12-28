#ifndef TRADING_BOT_OANDA_REST_H
#define TRADING_BOT_OANDA_REST_H

#include "trading_bot/bar.h"
#include "trading_bot/oanda_json.h"
#include "trading_bot/broker.h"

#define TB_OANDA_REST_API_KEY_MAX 128u
#define TB_OANDA_REST_BASE_URL_MAX 256u

typedef struct tb_oanda_rest tb_oanda_rest;

/* `base_url` must be scheme+host(+port) with no path, e.g.
 * "https://api-fxpractice.oanda.com". Returns NULL if TLS is unavailable. */
tb_oanda_rest *tb_oanda_rest_create(const char *api_key, const char *base_url);
void tb_oanda_rest_destroy(tb_oanda_rest *rest);

/* GET /v3/accounts/{accountID}/instruments/{instrument}/candles?granularity=..&count=..&price=M
 * Returns TB_BROKER_OK and writes *out_count bars. */
int tb_oanda_rest_candles(tb_oanda_rest *rest,
                          const char *account_id, const char *instrument,
                          tb_granularity gran,
                          int count, tb_bar *out, size_t max,
                          size_t *out_count);

/* Account-scoped candle history. Results are filtered to [from_ms,to_ms). */
int tb_oanda_rest_candles_range(tb_oanda_rest *rest,
                                const char *account_id, const char *instrument,
                                tb_granularity gran,
                                uint64_t from_ms, uint64_t to_ms,
                                tb_bar *out, size_t max, size_t *out_count);

/* GET /v3/accounts/{accountID}/instruments — loads account instruments into
 * a symbol map (internal = name with underscores stripped). */
int tb_oanda_rest_instruments(tb_oanda_rest *rest, const char *account_id,
                              tb_symbol_map_entry *out, size_t max,
                              size_t *out_count);

#endif
