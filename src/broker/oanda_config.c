#define _POSIX_C_SOURCE 200809L
#include "trading_bot/oanda.h"

#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static char *trim(char *s) {
    char *end;
    while (isspace((unsigned char)*s)) ++s;
    end = s + strlen(s);
    while (end > s && isspace((unsigned char)end[-1])) --end;
    *end = '\0';
    return s;
}

static int ini_get(const char *path, const char *wanted_section,
                   const char *wanted_key, char *out, size_t cap) {
    FILE *f;
    char line[1024];
    int in_section = 0;
    if (!path || !wanted_section || !wanted_key || !out || cap == 0) return TB_BROKER_ERR_ARG;
    f = fopen(path, "r");
    if (!f) return TB_BROKER_ERR_IO;
    while (fgets(line, sizeof line, f)) {
        char *p = trim(line);
        if (*p == '\0' || *p == '#' || *p == ';') continue;
        if (*p == '[') {
            char *close = strchr(p + 1, ']');
            if (!close) continue;
            *close = '\0';
            in_section = strcmp(trim(p + 1), wanted_section) == 0;
            continue;
        }
        if (in_section) {
            char *eq = strchr(p, '=');
            if (eq) {
                char *key, *value;
                *eq = '\0';
                key = trim(p);
                value = trim(eq + 1);
                if (strcmp(key, wanted_key) == 0) {
                    size_t n = strlen(value);
                    if (n >= cap) { fclose(f); return TB_BROKER_ERR_RANGE; }
                    memcpy(out, value, n + 1);
                    fclose(f);
                    return TB_BROKER_OK;
                }
            }
        }
    }
    fclose(f);
    return TB_BROKER_ERR_PARSE;
}

static int resolve_env_field(char *field, size_t cap) {
    const char *value;
    size_t n;
    if (strncmp(field, "env:", 4) != 0) return TB_BROKER_OK;
    value = getenv(field + 4);
    if (!value) return TB_BROKER_ERR_ARG;
    n = strlen(value);
    if (n >= cap) return TB_BROKER_ERR_RANGE;
    memcpy(field, value, n + 1);
    return TB_BROKER_OK;
}

int tb_oanda_config_load_file(const char *path,
                              tb_oanda_config_storage *storage,
                              tb_oanda_config *cfg) {
    int rc;
    if (!path || !storage || !cfg) return TB_BROKER_ERR_ARG;
    memset(storage, 0, sizeof *storage);
    memset(cfg, 0, sizeof *cfg);
#define GET_CONFIG(k, f) do { \
    rc = ini_get(path, "oanda", k, storage->f, sizeof storage->f); \
    if (rc != TB_BROKER_OK) return rc; \
} while (0)
    GET_CONFIG("api_key", api_key);
    GET_CONFIG("account_id", account_id);
    GET_CONFIG("instruments", instruments);
    GET_CONFIG("stream_url", stream_url);
    GET_CONFIG("api_base_url", api_base_url);
#undef GET_CONFIG
    cfg->api_key = storage->api_key;
    cfg->account_id = storage->account_id;
    cfg->instruments = storage->instruments;
    cfg->stream_url = storage->stream_url;
    cfg->api_base_url = storage->api_base_url;
    return TB_BROKER_OK;
}

int tb_oanda_config_resolve_env(tb_oanda_config_storage *storage) {
    int rc;
    if (!storage) return TB_BROKER_ERR_ARG;
#define RESOLVE(f) do { rc = resolve_env_field(storage->f, sizeof storage->f); \
    if (rc != TB_BROKER_OK) return rc; } while (0)
    RESOLVE(api_key);
    RESOLVE(account_id);
    RESOLVE(instruments);
    RESOLVE(stream_url);
    RESOLVE(api_base_url);
#undef RESOLVE
    return TB_BROKER_OK;
}
