#include "trading_bot/quote.h"
#include <math.h>
int tb_quote_valid(const tb_quote *q) {
    return q && q->timestamp_ms && isfinite(q->bid) && isfinite(q->ask)
           && q->bid > 0.0 && q->ask >= q->bid;
}
int tb_quote_fresh(const tb_quote *q, uint64_t now, uint64_t max_age) {
    return tb_quote_valid(q) && now >= q->timestamp_ms
           && now - q->timestamp_ms <= max_age;
}
