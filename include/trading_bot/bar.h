#ifndef TRADING_BOT_BAR_H
#define TRADING_BOT_BAR_H

#include <stddef.h>
#include <stdint.h>

#include "trading_bot/broker.h"

typedef enum {
    TB_GRAN_M1 = 0,
    TB_GRAN_M5,
    TB_GRAN_M15,
    TB_GRAN_H1,
    TB_GRAN_H4,
    TB_GRAN_D,
    TB_GRAN_COUNT
} tb_granularity;

typedef struct {
    tb_broker_id broker;
    char symbol[TB_BROKER_SYMBOL_MAX];
    uint64_t open_ts_ms;
    uint64_t close_ts_ms;
    tb_granularity granularity;
    double open;
    double high;
    double low;
    double close;
    double volume;
    int complete;
} tb_bar;

typedef struct {
    tb_bar *items;
    size_t capacity;
    size_t head;
    size_t count;
    uint64_t dropped;
} tb_bar_ring;

uint64_t tb_granularity_ms(tb_granularity g);
const char *tb_granularity_code(tb_granularity g);
int tb_granularity_from_code(const char *code, tb_granularity *out);

int tb_bar_valid(const tb_bar *bar);

void tb_bar_ring_init(tb_bar_ring *ring, tb_bar *storage, size_t capacity);
int tb_bar_ring_push(tb_bar_ring *ring, const tb_bar *bar);
const tb_bar *tb_bar_ring_at(const tb_bar_ring *ring, size_t index);

#endif
