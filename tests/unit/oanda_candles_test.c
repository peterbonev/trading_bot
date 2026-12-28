#include "trading_bot/oanda_candles.h"
#include "trading_bot/oanda_json.h"

#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifndef TB_FIXTURE_DIR
#error "TB_FIXTURE_DIR must be defined by the build"
#endif

#define CHECK(x) do { if (!(x)) { \
    fprintf(stderr, "FAIL line %d: %s\n", __LINE__, #x); return 1; } } while (0)

static char *read_fixture(const char *path, size_t *out_len) {
    FILE *f = fopen(path, "rb");
    char *buf;
    long sz;
    if (!f) return NULL;
    fseek(f, 0, SEEK_END);
    sz = ftell(f);
    fseek(f, 0, SEEK_SET);
    buf = malloc((size_t)sz + 1);
    if (!buf) { fclose(f); return NULL; }
    if (fread(buf, 1, (size_t)sz, f) != (size_t)sz) {
        free(buf); fclose(f); return NULL;
    }
    buf[sz] = '\0';
    fclose(f);
    *out_len = (size_t)sz;
    return buf;
}

int main(void) {
    char path[512];
    char *json;
    size_t len = 0;
    tb_bar bars[8];
    size_t count = 0;
    int rc;

    snprintf(path, sizeof path, "%s/oanda_candles_m1.json", TB_FIXTURE_DIR);
    json = read_fixture(path, &len);
    if (!json) { fprintf(stderr, "read %s failed\n", path); return 1; }

    rc = tb_oanda_parse_candles(json, len, TB_BROKER_OANDA, "EUR_USD",
                                TB_GRAN_M1, bars, 8, &count);
    CHECK(rc == TB_BROKER_OK);
    CHECK(count == 3);

    CHECK(strcmp(bars[0].symbol, "EUR_USD") == 0);
    CHECK(bars[0].open_ts_ms == 1797595200000ULL);
    CHECK(bars[0].close_ts_ms == 1797595260000ULL);
    CHECK(bars[0].complete == 1);
    CHECK(fabs(bars[0].open - 1.1) < 1e-12);
    CHECK(fabs(bars[0].high - 1.1002) < 1e-12);
    CHECK(fabs(bars[0].low - 1.0998) < 1e-12);
    CHECK(fabs(bars[0].close - 1.1001) < 1e-12);
    CHECK(fabs(bars[0].volume - 1234.0) < 1e-9);

    CHECK(bars[1].open_ts_ms == 1797595260000ULL);
    CHECK(bars[1].complete == 1);

    CHECK(bars[2].open_ts_ms == 1797595320000ULL);
    CHECK(bars[2].complete == 0);

    /* ms_to_iso8601 round-trip */
    {
        char buf[40];
        uint64_t ts;
        CHECK(tb_json_ms_to_iso8601(1797595200000ULL, buf, sizeof buf) > 0);
        CHECK(strcmp(buf, "2026-12-18T12:00:00.000000Z") == 0);
        CHECK(tb_json_iso8601_to_ms(buf, strlen(buf), &ts));
        CHECK(ts == 1797595200000ULL);
    }

    free(json);
    puts("oanda_candles PASS");
    return 0;
}
