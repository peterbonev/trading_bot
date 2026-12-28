#include "trading_bot/gap_fill.h"

#include <stdio.h>

#define CHECK(x) do { if (!(x)) { \
    fprintf(stderr, "FAIL line %d: %s\n", __LINE__, #x); return 1; } } while (0)

int main(void) {
    tb_gap g;
    int rc;

    /* No gap: first tick lands in the bar right after the known close. */
    rc = tb_gap_detect(120000, 121000, TB_GRAN_M1, &g);
    CHECK(rc == 0);

    /* No gap: first tick at exact close. */
    rc = tb_gap_detect(120000, 120000, TB_GRAN_M1, &g);
    CHECK(rc == 0);

    /* No gap: first tick before close (out-of-order). */
    rc = tb_gap_detect(120000, 118000, TB_GRAN_M1, &g);
    CHECK(rc == 0);

    /* Gap: 3 M1 bars missing. last close = 120000 (bar ending at 2:00),
     * first tick at 300000 (bucket start 300000). Missing: [120000,180000),
     * [180000,240000), [240000,300000) -> 3 bars. */
    rc = tb_gap_detect(120000, 300500, TB_GRAN_M1, &g);
    CHECK(rc == 1);
    CHECK(g.gap_start_ms == 120000);
    CHECK(g.gap_end_ms == 300000);
    CHECK(g.missing_bars == 3);
    CHECK(g.granularity == TB_GRAN_M1);

    /* Gap with granularity M5: last close 300000, first tick 900000 ->
     * missing 2 x M5 bars. */
    rc = tb_gap_detect(300000, 900000, TB_GRAN_M5, &g);
    CHECK(rc == 1);
    CHECK(g.missing_bars == 2);

    /* Bad args */
    CHECK(tb_gap_detect(0, 1000, TB_GRAN_M1, NULL) < 0);
    {
        /* TB_GRAN_COUNT is invalid */
        CHECK(tb_gap_detect(0, 1000, TB_GRAN_COUNT, &g) < 0);
    }

    puts("gap_fill PASS");
    return 0;
}
