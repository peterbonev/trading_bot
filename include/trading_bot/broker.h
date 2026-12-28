#ifndef TRADING_BOT_BROKER_H
#define TRADING_BOT_BROKER_H

#include <stddef.h>

#define TB_BROKER_SYMBOL_MAX 32u

typedef enum {
    TB_BROKER_OANDA = 0,
    TB_BROKER_COUNT
} tb_broker_id;

enum {
    TB_BROKER_OK = 0,
    TB_BROKER_ERR_ARG = -1,
    TB_BROKER_ERR_RANGE = -2,
    TB_BROKER_ERR_PARSE = -3,
    TB_BROKER_ERR_IO = -4
};

typedef struct {
    char internal[TB_BROKER_SYMBOL_MAX];
    char native[TB_BROKER_SYMBOL_MAX];
    unsigned price_scale;
} tb_symbol_map_entry;

const tb_symbol_map_entry *tb_symbol_map_find(const tb_symbol_map_entry *entries,
                                               size_t count,
                                               const char *internal);
int tb_symbol_map_to_internal(const tb_symbol_map_entry *entries, size_t count,
                              const char *native, char *out, size_t out_cap);

#endif
