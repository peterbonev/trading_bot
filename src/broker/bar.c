#include "trading_bot/bar.h"

#include <string.h>

uint64_t tb_granularity_ms(tb_granularity g) {
    switch (g) {
    case TB_GRAN_M1:  return 60ULL * 1000ULL;
    case TB_GRAN_M5:  return 5ULL * 60ULL * 1000ULL;
    case TB_GRAN_M15: return 15ULL * 60ULL * 1000ULL;
    case TB_GRAN_H1:  return 60ULL * 60ULL * 1000ULL;
    case TB_GRAN_H4:  return 4ULL * 60ULL * 60ULL * 1000ULL;
    case TB_GRAN_D:   return 24ULL * 60ULL * 60ULL * 1000ULL;
    default:          return 0;
    }
}

const char *tb_granularity_code(tb_granularity g) {
    switch (g) {
    case TB_GRAN_M1:  return "M1";
    case TB_GRAN_M5:  return "M5";
    case TB_GRAN_M15: return "M15";
    case TB_GRAN_H1:  return "H1";
    case TB_GRAN_H4:  return "H4";
    case TB_GRAN_D:   return "D";
    default:          return NULL;
    }
}

int tb_granularity_from_code(const char *code, tb_granularity *out) {
    tb_granularity g;
    if (!code || !out) return TB_BROKER_ERR_ARG;
    for (g = 0; g < TB_GRAN_COUNT; ++g) {
        if (strcmp(code, tb_granularity_code(g)) == 0) {
            *out = g;
            return TB_BROKER_OK;
        }
    }
    return TB_BROKER_ERR_RANGE;
}

int tb_bar_valid(const tb_bar *bar) {
    if (!bar) return 0;
    if ((unsigned)bar->broker >= (unsigned)TB_BROKER_COUNT) return 0;
    if (bar->symbol[0] == '\0') return 0;
    if (!memchr(bar->symbol, '\0', sizeof bar->symbol)) return 0;
    if (bar->close_ts_ms <= bar->open_ts_ms) return 0;
    if (tb_granularity_ms(bar->granularity) == 0) return 0;
    return 1;
}

void tb_bar_ring_init(tb_bar_ring *ring, tb_bar *storage, size_t capacity) {
    if (!ring) return;
    ring->items = storage;
    ring->capacity = storage ? capacity : 0;
    ring->head = 0;
    ring->count = 0;
    ring->dropped = 0;
}

int tb_bar_ring_push(tb_bar_ring *ring, const tb_bar *bar) {
    size_t idx;
    int dropped = 0;
    if (!ring || !ring->items || ring->capacity == 0 || !bar) {
        return TB_BROKER_ERR_ARG;
    }
    if (ring->count == ring->capacity) {
        ring->head = (ring->head + 1) % ring->capacity;
        ring->count--;
        ring->dropped++;
        dropped = 1;
    }
    idx = (ring->head + ring->count) % ring->capacity;
    ring->items[idx] = *bar;
    ring->count++;
    return dropped;
}

const tb_bar *tb_bar_ring_at(const tb_bar_ring *ring, size_t index) {
    size_t idx;
    if (!ring || !ring->items || index >= ring->count) return NULL;
    idx = (ring->head + index) % ring->capacity;
    return &ring->items[idx];
}
