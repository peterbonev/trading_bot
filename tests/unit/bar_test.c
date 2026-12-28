#include "trading_bot/bar.h"

#include <stdio.h>
#include <string.h>

#define CHECK(x) do { if (!(x)) { \
    fprintf(stderr, "FAIL line %d: %s\n", __LINE__, #x); return 1; } } while (0)

int main(void) {
    tb_bar bars[2];
    tb_bar_ring ring;
    tb_bar a = {TB_BROKER_OANDA, "EUR_USD", 1000, 61000, TB_GRAN_M1,
                1.0, 1.1, 0.9, 1.05, 100.0, 1};
    tb_bar b = a, c = a;
    b.open_ts_ms = 61000; b.close_ts_ms = 121000;
    c.open_ts_ms = 121000; c.close_ts_ms = 181000;

    CHECK(tb_granularity_ms(TB_GRAN_M1) == 60000);
    CHECK(tb_granularity_ms(TB_GRAN_M15) == 15 * 60000);
    CHECK(tb_granularity_ms(TB_GRAN_H1) == 3600000);
    CHECK(tb_granularity_ms(TB_GRAN_D) == 86400000);
    CHECK(strcmp(tb_granularity_code(TB_GRAN_M5), "M5") == 0);

    {
        tb_granularity g;
        CHECK(tb_granularity_from_code("M1", &g) == TB_BROKER_OK && g == TB_GRAN_M1);
        CHECK(tb_granularity_from_code("H4", &g) == TB_BROKER_OK && g == TB_GRAN_H4);
        CHECK(tb_granularity_from_code("X9", &g) != TB_BROKER_OK);
    }

    CHECK(tb_bar_valid(&a) == 1);
    {
        tb_bar bad = a;
        bad.close_ts_ms = bad.open_ts_ms;
        CHECK(tb_bar_valid(&bad) == 0);
    }

    tb_bar_ring_init(&ring, bars, 2);
    CHECK(tb_bar_ring_push(&ring, &a) == 0);
    CHECK(tb_bar_ring_push(&ring, &b) == 0);
    CHECK(tb_bar_ring_push(&ring, &c) == 1);
    CHECK(ring.count == 2 && ring.dropped == 1);
    CHECK(tb_bar_ring_at(&ring, 0)->open_ts_ms == 61000);
    CHECK(tb_bar_ring_at(&ring, 1)->open_ts_ms == 121000);

    puts("bar PASS");
    return 0;
}
