#include "trading_bot/bar.h"
#include "trading_bot/oanda.h"
#include "trading_bot/oanda_rest.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static void usage(const char *argv0) {
    fprintf(stderr,
        "usage: %s [--config PATH]\n"
        "       %s [--config PATH] candles SYMBOL GRAN COUNT\n"
        "       %s [--config PATH] instruments\n"
        "GRAN is one of: M1 M5 M15 H1 H4 D\n",
        argv0, argv0, argv0);
}

int main(int argc, char **argv) {
    const char *cfg_path = "config/oanda.demo.ini";
    tb_oanda_config_storage storage;
    tb_oanda_config cfg;
    tb_oanda_rest *rest;
    int argi = 1, rc;

    while (argi < argc && argv[argi][0] == '-' && argv[argi][1] == '-') {
        if (strcmp(argv[argi], "--config") == 0 && argi + 1 < argc) {
            cfg_path = argv[argi + 1];
            argi += 2;
        } else {
            usage(argv[0]);
            return 2;
        }
    }
    if (argi >= argc) { usage(argv[0]); return 2; }

    rc = tb_oanda_config_load_file(cfg_path, &storage, &cfg);
    if (rc != TB_BROKER_OK) {
        fprintf(stderr, "config load failed: %d\n", rc);
        return 1;
    }
    rc = tb_oanda_config_resolve_env(&storage);
    if (rc != TB_BROKER_OK) {
        fprintf(stderr, "env resolution failed\n");
        return 1;
    }
    if (!cfg.api_base_url || !*cfg.api_base_url) {
        fprintf(stderr, "api_base_url missing in %s\n", cfg_path);
        return 1;
    }

    rest = tb_oanda_rest_create(cfg.api_key, cfg.api_base_url);
    if (!rest) {
        fprintf(stderr, "rest create failed (OpenSSL missing?)\n");
        return 1;
    }

    if (strcmp(argv[argi], "candles") == 0) {
        tb_granularity gran;
        tb_bar bars[500];
        size_t got = 0, k;
        int count;
        if (argi + 3 >= argc) { usage(argv[0]); tb_oanda_rest_destroy(rest); return 2; }
        if (tb_granularity_from_code(argv[argi + 2], &gran) != TB_BROKER_OK) {
            fprintf(stderr, "bad granularity: %s\n", argv[argi + 2]);
            tb_oanda_rest_destroy(rest);
            return 2;
        }
        count = atoi(argv[argi + 3]);
        rc = tb_oanda_rest_candles(rest, cfg.account_id, argv[argi + 1], gran, count,
                                    bars, 500, &got);
        if (rc != TB_BROKER_OK) {
            fprintf(stderr, "candles failed: %d\n", rc);
            tb_oanda_rest_destroy(rest);
            return 1;
        }
        for (k = 0; k < got; ++k) {
            printf("%s,%llu,%.5f,%.5f,%.5f,%.5f,%.0f,%s\n",
                   bars[k].symbol,
                   (unsigned long long)bars[k].open_ts_ms,
                   bars[k].open, bars[k].high, bars[k].low, bars[k].close,
                   bars[k].volume,
                   bars[k].complete ? "C" : "I");
        }
    } else if (strcmp(argv[argi], "instruments") == 0) {
        tb_symbol_map_entry entries[128];
        size_t got = 0, k;
        rc = tb_oanda_rest_instruments(rest, cfg.account_id,
                                        entries, 128, &got);
        if (rc != TB_BROKER_OK) {
            fprintf(stderr, "instruments failed: %d\n", rc);
            tb_oanda_rest_destroy(rest);
            return 1;
        }
        for (k = 0; k < got; ++k) {
            printf("%s,%s,%u\n",
                   entries[k].internal, entries[k].native,
                   entries[k].price_scale);
        }
    } else {
        usage(argv[0]);
        tb_oanda_rest_destroy(rest);
        return 2;
    }

    tb_oanda_rest_destroy(rest);
    return 0;
}
