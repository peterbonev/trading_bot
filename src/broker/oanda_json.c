#include "trading_bot/oanda_json.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int parse_digits(const char *s, size_t len, size_t pos, unsigned n,
                        unsigned *out) {
    unsigned v = 0;
    size_t i;
    if (pos + n > len) return 0;
    for (i = 0; i < n; ++i) {
        char c = s[pos + i];
        if (c < '0' || c > '9') return 0;
        v = v * 10u + (unsigned)(c - '0');
    }
    *out = v;
    return 1;
}

static unsigned days_in_month(unsigned y, unsigned m) {
    static const unsigned days[12] = {31, 28, 31, 30, 31, 30,
                                      31, 31, 30, 31, 30, 31};
    if (m == 2 && ((y % 4u == 0u && y % 100u != 0u) || y % 400u == 0u)) {
        return 29u;
    }
    return days[m - 1u];
}

static int64_t days_from_civil(int y, unsigned m, unsigned d) {
    int era;
    unsigned yoe, mp, doy, doe;
    y -= m <= 2u;
    era = (y >= 0 ? y : y - 399) / 400;
    yoe = (unsigned)(y - era * 400);
    mp = (m > 2u) ? (m - 3u) : (m + 9u);
    doy = (153u * mp + 2u) / 5u + d - 1u;
    doe = yoe * 365u + yoe / 4u - yoe / 100u + doy;
    return (int64_t)era * 146097LL + (int64_t)doe - 719468LL;
}

static void civil_from_days(int64_t z, int *y, unsigned *m, unsigned *d) {
    int64_t era;
    unsigned doe, yoe, doy, mp, y_, d_, m_;
    z += 719468;
    era = (z >= 0 ? z : z - 146096) / 146097;
    doe = (unsigned)(z - era * 146097);
    yoe = (doe - doe / 1460u + doe / 36524u - doe / 146096u) / 365u;
    y_ = (unsigned)((int64_t)yoe + era * 400);
    doy = doe - (365u * yoe + yoe / 4u - yoe / 100u);
    mp = (5u * doy + 2u) / 153u;
    d_ = doy - (153u * mp + 2u) / 5u + 1u;
    m_ = mp < 10u ? mp + 3u : mp - 9u;
    *y = (int)(y_ + (m_ <= 2u));
    *m = m_;
    *d = d_;
}

int tb_json_key_pos(const char *line, size_t len, size_t start,
                    const char *key, size_t *out) {
    size_t klen, i;
    if (!line || !key || !out) return 0;
    klen = strlen(key);
    if (klen == 0 || start >= len || len - start < klen + 2) return 0;
    for (i = start; i + klen + 2 <= len; ++i) {
        if (line[i] == '"' && memcmp(line + i + 1, key, klen) == 0 &&
            line[i + 1 + klen] == '"') {
            size_t j = i + klen + 2;
            while (j < len && (line[j] == ' ' || line[j] == '\t')) ++j;
            if (j < len && line[j] == ':') {
                ++j;
                while (j < len && (line[j] == ' ' || line[j] == '\t')) ++j;
                *out = j;
                return 1;
            }
        }
    }
    return 0;
}

int tb_json_string_at(const char *line, size_t len, size_t pos,
                      char *out, size_t cap) {
    size_t i = pos, n = 0;
    if (pos >= len || line[pos] != '"' || cap == 0) return 0;
    ++i;
    while (i < len && line[i] != '"') {
        char c = line[i++];
        if (c == '\\') {
            if (i >= len) return 0;
            c = line[i++];
            if (c != '"' && c != '\\' && c != '/') return 0;
        }
        if (n + 1 >= cap) return 0;
        out[n++] = c;
    }
    if (i >= len) return 0;
    out[n] = '\0';
    return 1;
}

int tb_json_number_at(const char *line, size_t len, size_t pos, double *out) {
    char buf[64];
    size_t i = pos, n = 0;
    int digits_seen = 0;
    if (pos >= len) return 0;
    if (line[i] == '"') i++;
    if (i >= len) return 0;
    if (line[i] == '-') {
        if (n + 1 >= sizeof buf) return 0;
        buf[n++] = line[i++];
    }
    while (i < len && line[i] >= '0' && line[i] <= '9') {
        if (n + 1 >= sizeof buf) return 0;
        buf[n++] = line[i++];
        digits_seen = 1;
    }
    if (!digits_seen) return 0;
    if (i < len && line[i] == '.') {
        if (n + 1 >= sizeof buf) return 0;
        buf[n++] = line[i++];
        while (i < len && line[i] >= '0' && line[i] <= '9') {
            if (n + 1 >= sizeof buf) return 0;
            buf[n++] = line[i++];
        }
    }
    if (i < len && (line[i] == 'e' || line[i] == 'E')) {
        if (n + 1 >= sizeof buf) return 0;
        buf[n++] = line[i++];
        if (i < len && (line[i] == '+' || line[i] == '-')) {
            if (n + 1 >= sizeof buf) return 0;
            buf[n++] = line[i++];
        }
        digits_seen = 0;
        while (i < len && line[i] >= '0' && line[i] <= '9') {
            if (n + 1 >= sizeof buf) return 0;
            buf[n++] = line[i++];
            digits_seen = 1;
        }
        if (!digits_seen) return 0;
    }
    buf[n] = '\0';
    {
        char *end = NULL;
        double v = strtod(buf, &end);
        if (end != buf + n) return 0;
        *out = v;
        return 1;
    }
}

int tb_json_bool_at(const char *line, size_t len, size_t pos, int *out) {
    if (!line || !out || pos >= len) return 0;
    if (pos + 4 <= len && memcmp(line + pos, "true", 4) == 0) {
        *out = 1;
        return 1;
    }
    if (pos + 5 <= len && memcmp(line + pos, "false", 5) == 0) {
        *out = 0;
        return 1;
    }
    return 0;
}

int tb_json_iso8601_to_ms(const char *s, size_t len, uint64_t *out) {
    unsigned y, mo, d, h, mi, sec, frac = 0, frac_digits = 0;
    size_t i;
    int64_t days;
    if (!s || !out || len < 20) return 0;
    if (!parse_digits(s, len, 0, 4, &y) || s[4] != '-' ||
        !parse_digits(s, len, 5, 2, &mo) || s[7] != '-' ||
        !parse_digits(s, len, 8, 2, &d) ||
        (s[10] != 'T' && s[10] != ' ') ||
        !parse_digits(s, len, 11, 2, &h) || s[13] != ':' ||
        !parse_digits(s, len, 14, 2, &mi) || s[16] != ':' ||
        !parse_digits(s, len, 17, 2, &sec)) {
        return 0;
    }
    if (mo < 1 || mo > 12 || d < 1 || d > days_in_month(y, mo) ||
        h > 23 || mi > 59 || sec > 60) {
        return 0;
    }
    i = 19;
    if (i < len && s[i] == '.') {
        ++i;
        while (i < len && s[i] >= '0' && s[i] <= '9') {
            if (frac_digits < 9) {
                frac = frac * 10u + (unsigned)(s[i] - '0');
                frac_digits++;
            }
            ++i;
        }
        if (frac_digits == 0) return 0;
        while (frac_digits < 3) { frac *= 10u; frac_digits++; }
        while (frac_digits > 3) { frac /= 10u; frac_digits--; }
    }
    if (i >= len || s[i] != 'Z') return 0;
    days = days_from_civil((int)y, mo, d);
    *out = (uint64_t)(days * 86400000LL + (int64_t)h * 3600000LL +
                      (int64_t)mi * 60000LL + (int64_t)sec * 1000LL +
                      (int64_t)frac);
    return 1;
}

int tb_json_ms_to_iso8601(uint64_t ms, char *out, size_t cap) {
    int64_t days, rem;
    int y;
    unsigned mo, d, h, mi, s, frac;
    int n;
    if (!out || cap < 25) return -1;
    days = (int64_t)(ms / 86400000ULL);
    rem = (int64_t)(ms % 86400000ULL);
    civil_from_days(days, &y, &mo, &d);
    h = (unsigned)(rem / 3600000);
    rem %= 3600000;
    mi = (unsigned)(rem / 60000);
    rem %= 60000;
    s = (unsigned)(rem / 1000);
    frac = (unsigned)(rem % 1000) * 1000u;
    n = snprintf(out, cap, "%04d-%02u-%02uT%02u:%02u:%02u.%06uZ",
                 y, mo, d, h, mi, s, frac);
    return n > 0 && (size_t)n < cap ? n : -1;
}

size_t tb_json_find_matching(const char *s, size_t len, size_t open_pos,
                             char open_ch, char close_ch) {
    int depth = 0;
    size_t i;
    if (!s || open_pos >= len) return len;
    for (i = open_pos; i < len; ++i) {
        if (s[i] == open_ch) depth++;
        else if (s[i] == close_ch) {
            depth--;
            if (depth == 0) return i;
        }
    }
    return len;
}
