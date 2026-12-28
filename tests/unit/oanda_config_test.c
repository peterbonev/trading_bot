#define _POSIX_C_SOURCE 200809L
#include "trading_bot/oanda.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#define CHECK(x) do { if (!(x)) { \
    fprintf(stderr, "FAIL line %d: %s\n", __LINE__, #x); return 1; } } while (0)

int main(void) {
    char path[] = "/tmp/tb-oanda-config-XXXXXX";
    int fd = mkstemp(path);
    FILE *f;
    tb_oanda_config_storage storage;
    tb_oanda_config cfg;
    CHECK(fd >= 0);
    f = fdopen(fd, "w");
    CHECK(f != NULL);
    CHECK(fputs("[oanda]\napi_key = env:TB_TEST_API_KEY\n"
                "account_id = env:TB_TEST_ACCOUNT_ID\n"
                "instruments = EUR_USD\n"
                "stream_url = https://example.test/stream\n"
                "api_base_url = https://api-fxpractice.oanda.com\n", f) >= 0);
    CHECK(fclose(f) == 0);
    CHECK(setenv("TB_TEST_API_KEY", "test-key", 1) == 0);
    CHECK(setenv("TB_TEST_ACCOUNT_ID", "test-account", 1) == 0);
    CHECK(tb_oanda_config_load_file(path, &storage, &cfg) == TB_BROKER_OK);
    CHECK(strcmp(cfg.api_base_url, "https://api-fxpractice.oanda.com") == 0);
    CHECK(tb_oanda_config_resolve_env(&storage) == TB_BROKER_OK);
    CHECK(strcmp(storage.api_key, "test-key") == 0);
    CHECK(strcmp(storage.account_id, "test-account") == 0);
    CHECK(unlink(path) == 0);
    puts("oanda_config PASS");
    return 0;
}
