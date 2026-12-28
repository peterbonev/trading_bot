#include "trading_bot/oanda_json.h"
#include "trading_bot/broker.h"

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

/* Replicates the instrument parser logic without needing OpenSSL. */
static size_t parse_instruments(const char *body, size_t len,
                                tb_symbol_map_entry *out, size_t max) {
    size_t arr = 0, i, count = 0;
    if (!tb_json_key_pos(body, len, 0, "instruments", &arr)) return 0;
    while (arr < len && body[arr] != '[') arr++;
    if (arr >= len) return 0;
    arr++;
    i = arr;
    while (i < len && count < max) {
        while (i < len && (body[i] == ' ' || body[i] == '\t' ||
                           body[i] == '\n' || body[i] == '\r' ||
                           body[i] == ',')) i++;
        if (i >= len || body[i] == ']') break;
        if (body[i] != '{') break;
        {
            size_t end = tb_json_find_matching(body, len, i, '{', '}');
            char name[TB_BROKER_SYMBOL_MAX];
            size_t pos;
            int prec = 5;
            if (end >= len) break;
            if (tb_json_key_pos(body, end, i, "name", &pos) &&
                tb_json_string_at(body, end, pos, name, sizeof name)) {
                size_t j = 0, k;
                memset(&out[count], 0, sizeof out[count]);
                for (k = 0; k < strlen(name) && j + 1 < sizeof out[count].internal; ++k) {
                    if (name[k] != '_') out[count].internal[j++] = name[k];
                }
                out[count].internal[j] = '\0';
                snprintf(out[count].native, sizeof out[count].native, "%s", name);
                if (tb_json_key_pos(body, end, i, "displayPrecision", &pos)) {
                    double v;
                    if (tb_json_number_at(body, end, pos, &v) && v >= 0) {
                        prec = (int)v;
                    }
                }
                out[count].price_scale = (unsigned)prec;
                count++;
            }
            i = end + 1;
        }
    }
    return count;
}

int main(void) {
    char path[512];
    char *json;
    size_t len = 0, count;
    tb_symbol_map_entry entries[8];
    char internal[TB_BROKER_SYMBOL_MAX];

    snprintf(path, sizeof path, "%s/oanda_instruments.json", TB_FIXTURE_DIR);
    json = read_fixture(path, &len);
    if (!json) { fprintf(stderr, "read %s failed\n", path); return 1; }

    count = parse_instruments(json, len, entries, 8);
    CHECK(count == 3);

    CHECK(strcmp(entries[0].internal, "EURUSD") == 0);
    CHECK(strcmp(entries[0].native, "EUR_USD") == 0);
    CHECK(entries[0].price_scale == 5);

    CHECK(strcmp(entries[1].internal, "GBPUSD") == 0);
    CHECK(strcmp(entries[1].native, "GBP_USD") == 0);

    CHECK(strcmp(entries[2].internal, "USDJPY") == 0);
    CHECK(strcmp(entries[2].native, "USD_JPY") == 0);
    CHECK(entries[2].price_scale == 3);

    CHECK(tb_symbol_map_to_internal(entries, count, "EUR_USD",
                                    internal, sizeof internal) == TB_BROKER_OK);
    CHECK(strcmp(internal, "EURUSD") == 0);

    CHECK(tb_symbol_map_find(entries, count, "EURUSD") != NULL);

    free(json);
    puts("oanda_symbols PASS");
    return 0;
}
