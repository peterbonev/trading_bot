#include "trading_bot/oanda_candles.h"
#include "trading_bot/oanda_json.h"

#include <string.h>

static int parse_mid_field(const char *json, size_t mid_open, size_t mid_end,
                           const char *key, double *out) {
    size_t pos;
    if (!tb_json_key_pos(json, mid_end, mid_open, key, &pos)) return 0;
    return tb_json_number_at(json, mid_end, pos, out);
}

int tb_oanda_parse_candle_object(const char *json, size_t start, size_t end,
                                 tb_broker_id broker, const char *symbol,
                                 tb_granularity gran, tb_bar *out) {
    size_t pos;
    uint64_t ts;
    char timebuf[40];
    double o, h, l, c, vol = 0;
    int complete = 0;
    size_t mid_pos, mid_open, mid_end;
    uint64_t gran_ms;

    if (!json || !symbol || !out || start >= end) return TB_BROKER_ERR_ARG;
    gran_ms = tb_granularity_ms(gran);
    if (gran_ms == 0) return TB_BROKER_ERR_ARG;

    if (tb_json_key_pos(json, end, start, "complete", &pos)) {
        tb_json_bool_at(json, end, pos, &complete);
    }
    if (!tb_json_key_pos(json, end, start, "time", &pos) ||
        !tb_json_string_at(json, end, pos, timebuf, sizeof timebuf) ||
        !tb_json_iso8601_to_ms(timebuf, strlen(timebuf), &ts)) {
        return TB_BROKER_ERR_PARSE;
    }
    if (tb_json_key_pos(json, end, start, "volume", &pos)) {
        tb_json_number_at(json, end, pos, &vol);
    }

    if (!tb_json_key_pos(json, end, start, "mid", &mid_pos)) {
        return TB_BROKER_ERR_PARSE;
    }
    while (mid_pos < end && json[mid_pos] != '{') mid_pos++;
    if (mid_pos >= end) return TB_BROKER_ERR_PARSE;
    mid_open = mid_pos;
    mid_end = tb_json_find_matching(json, end, mid_open, '{', '}');
    if (mid_end >= end) return TB_BROKER_ERR_PARSE;

    if (!parse_mid_field(json, mid_open, mid_end, "o", &o) ||
        !parse_mid_field(json, mid_open, mid_end, "h", &h) ||
        !parse_mid_field(json, mid_open, mid_end, "l", &l) ||
        !parse_mid_field(json, mid_open, mid_end, "c", &c)) {
        return TB_BROKER_ERR_PARSE;
    }

    if (strlen(symbol) >= sizeof out->symbol) return TB_BROKER_ERR_RANGE;
    memset(out, 0, sizeof *out);
    out->broker = broker;
    memcpy(out->symbol, symbol, strlen(symbol) + 1);
    out->open_ts_ms = ts;
    out->close_ts_ms = ts + gran_ms;
    out->granularity = gran;
    out->open = o;
    out->high = h;
    out->low = l;
    out->close = c;
    out->volume = vol;
    out->complete = complete;
    return 1;
}

int tb_oanda_parse_candles(const char *json, size_t len,
                           tb_broker_id broker, const char *symbol,
                           tb_granularity gran,
                           tb_bar *out, size_t max, size_t *out_count) {
    size_t arr_pos, i;
    size_t count = 0;

    if (!json || !out || !out_count) return TB_BROKER_ERR_ARG;
    *out_count = 0;

    if (!tb_json_key_pos(json, len, 0, "candles", &arr_pos)) {
        return TB_BROKER_ERR_PARSE;
    }
    while (arr_pos < len && json[arr_pos] != '[') arr_pos++;
    if (arr_pos >= len) return TB_BROKER_ERR_PARSE;
    arr_pos++;

    i = arr_pos;
    while (i < len && count < max) {
        while (i < len && (json[i] == ' ' || json[i] == '\t' ||
                           json[i] == '\n' || json[i] == '\r' ||
                           json[i] == ',')) {
            i++;
        }
        if (i >= len || json[i] == ']') break;
        if (json[i] != '{') return TB_BROKER_ERR_PARSE;

        {
            size_t close = tb_json_find_matching(json, len, i, '{', '}');
            if (close >= len) return TB_BROKER_ERR_PARSE;
            if (tb_oanda_parse_candle_object(json, i, close + 1, broker,
                                             symbol, gran, &out[count]) == 1) {
                count++;
            }
            i = close + 1;
        }
    }

    *out_count = count;
    return TB_BROKER_OK;
}
