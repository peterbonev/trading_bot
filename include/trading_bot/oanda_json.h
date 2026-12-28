#ifndef TRADING_BOT_OANDA_JSON_H
#define TRADING_BOT_OANDA_JSON_H

#include <stddef.h>
#include <stdint.h>

/* Locate "key": starting at `start`, bounded by `len`. On success sets
 * *out to the byte offset just after ':'. Returns 1 on success, 0 if not found. */
int tb_json_key_pos(const char *line, size_t len, size_t start,
                    const char *key, size_t *out);

/* Parse a JSON string starting at `pos` (must be '"'). Writes up to cap-1
 * bytes plus a NUL into out. Returns 1 on success. */
int tb_json_string_at(const char *line, size_t len, size_t pos,
                      char *out, size_t cap);

/* Parse a JSON number starting at `pos`. Accepts both bare numbers and
 * quoted numbers (OANDA quotes prices as strings). Returns 1 on success. */
int tb_json_number_at(const char *line, size_t len, size_t pos, double *out);

/* Parse "true" or "false" at `pos`. Returns 1 on success. */
int tb_json_bool_at(const char *line, size_t len, size_t pos, int *out);

/* Parse an RFC3339 timestamp with 1-9 fractional digits and trailing 'Z'.
 * Returns 1 on success and sets *out to UTC milliseconds. */
int tb_json_iso8601_to_ms(const char *s, size_t len, uint64_t *out);

/* Format UTC ms as "YYYY-MM-DDTHH:MM:SS.ffffffZ" (6 fractional digits).
 * Returns bytes written, or negative on error. */
int tb_json_ms_to_iso8601(uint64_t ms, char *out, size_t cap);

/* Find matching open/close pair starting at `open_pos` (which must be open_ch).
 * Returns index of close_ch, or len if unbalanced. */
size_t tb_json_find_matching(const char *s, size_t len, size_t open_pos,
                             char open_ch, char close_ch);

#endif
