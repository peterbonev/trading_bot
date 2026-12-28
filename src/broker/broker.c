#include "trading_bot/broker.h"

#include <string.h>

const tb_symbol_map_entry *tb_symbol_map_find(const tb_symbol_map_entry *entries,
                                               size_t count,
                                               const char *internal) {
    size_t i;
    if (!entries || !internal) return NULL;
    for (i = 0; i < count; ++i) {
        if (strcmp(entries[i].internal, internal) == 0) return &entries[i];
    }
    return NULL;
}

int tb_symbol_map_to_internal(const tb_symbol_map_entry *entries, size_t count,
                              const char *native, char *out, size_t out_cap) {
    size_t i, n;
    if (!entries || !native || !out || out_cap == 0) return TB_BROKER_ERR_ARG;
    for (i = 0; i < count; ++i) {
        if (strcmp(entries[i].native, native) == 0) {
            n = strlen(entries[i].internal);
            if (n >= out_cap) return TB_BROKER_ERR_RANGE;
            memcpy(out, entries[i].internal, n + 1);
            return TB_BROKER_OK;
        }
    }
    return TB_BROKER_ERR_RANGE;
}
