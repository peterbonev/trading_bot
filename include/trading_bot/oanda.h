#ifndef TRADING_BOT_OANDA_H
#define TRADING_BOT_OANDA_H

#include "trading_bot/broker.h"

#define TB_OANDA_API_KEY_MAX 128u
#define TB_OANDA_ACCOUNT_ID_MAX 64u
#define TB_OANDA_URL_MAX 256u
#define TB_OANDA_INSTRUMENTS_MAX 512u

typedef struct {
    char api_key[TB_OANDA_API_KEY_MAX];
    char account_id[TB_OANDA_ACCOUNT_ID_MAX];
    char instruments[TB_OANDA_INSTRUMENTS_MAX];
    char stream_url[TB_OANDA_URL_MAX];
    char api_base_url[TB_OANDA_URL_MAX];
} tb_oanda_config_storage;

typedef struct {
    const char *api_key;
    const char *account_id;
    const char *instruments;
    const char *stream_url;
    const char *api_base_url;
} tb_oanda_config;

int tb_oanda_config_load_file(const char *path,
                              tb_oanda_config_storage *storage,
                              tb_oanda_config *cfg);
/* Resolves env: prefixes in the storage fields. */
int tb_oanda_config_resolve_env(tb_oanda_config_storage *storage);

#endif
