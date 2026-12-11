#ifndef TRADING_BOT_QUOTE_H
#define TRADING_BOT_QUOTE_H
#include <stdint.h>
/* UTC epoch milliseconds, same instrument and same quote units. */
typedef struct { uint64_t timestamp_ms; double bid, ask; } tb_quote;
int tb_quote_valid(const tb_quote *quote);
int tb_quote_fresh(const tb_quote *quote, uint64_t now_ms, uint64_t max_age_ms);
#endif
