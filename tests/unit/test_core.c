#include "trading_bot/status.h"
#include "trading_bot/quote.h"
#include <math.h>
#include <stdio.h>
#include <string.h>
#define CHECK(x) do { if (!(x)) { fprintf(stderr, "FAIL line %d\n", __LINE__); return 1; } } while (0)
int main(void) {
    tb_quote q = {1000, 1.1, 1.2};
    CHECK(strcmp(tb_release_status(), "PRODUCTION_HOLD") == 0);
    CHECK(tb_orders_authorized() == 0);
    CHECK(tb_quote_valid(&q));
    CHECK(tb_quote_fresh(&q, 1000, 0));
    CHECK(tb_quote_fresh(&q, 1100, 100));
    CHECK(!tb_quote_fresh(&q, 1101, 100));
    CHECK(!tb_quote_fresh(&q, 999, 100));
    CHECK(!tb_quote_valid(NULL));
    q.ask = NAN; CHECK(!tb_quote_valid(&q));
    q.ask = INFINITY; CHECK(!tb_quote_valid(&q));
    q.ask = 1.0; CHECK(!tb_quote_valid(&q));
    q.ask = 1.2; q.bid = 0; CHECK(!tb_quote_valid(&q));
    q.bid = 1.1; q.timestamp_ms = 0; CHECK(!tb_quote_valid(&q));
    puts("core contracts PASS");
    return 0;
}
