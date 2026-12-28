#include "trading_bot/oanda_rest.h"
#include "trading_bot/http_chunk.h"
#include "trading_bot/oanda_candles.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifdef TB_HAVE_OPENSSL

#include <errno.h>
#include <fcntl.h>
#include <netdb.h>
#include <poll.h>
#include <strings.h>
#include <sys/socket.h>
#include <sys/types.h>
#include <unistd.h>

#include <openssl/err.h>
#include <openssl/ssl.h>

#define TB_REST_BUF 512u * 1024u
#define TB_REST_HDR_TIMEOUT 10000

struct tb_oanda_rest {
    char api_key[TB_OANDA_REST_API_KEY_MAX];
    char base_url[TB_OANDA_REST_BASE_URL_MAX];
};

static int parse_base(const char *url, char *host, size_t host_cap,
                      char *port, size_t port_cap) {
    const char *p, *slash, *colon;
    size_t hlen;
    if (!url || strncmp(url, "https://", 8) != 0) return -1;
    p = url + 8;
    slash = strchr(p, '/');
    if (!slash) slash = p + strlen(p);
    colon = memchr(p, ':', (size_t)(slash - p));
    if (colon) {
        hlen = (size_t)(colon - p);
        snprintf(port, port_cap, "%.*s", (int)(slash - colon - 1), colon + 1);
    } else {
        hlen = (size_t)(slash - p);
        snprintf(port, port_cap, "443");
    }
    if (hlen >= host_cap) return -1;
    memcpy(host, p, hlen);
    host[hlen] = '\0';
    return 0;
}

static int safe_path_token(const char *s) {
    size_t i;
    if (!s || !*s) return 0;
    for (i = 0; s[i]; ++i) {
        unsigned char c = (unsigned char)s[i];
        if (!((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') ||
              (c >= '0' && c <= '9') || c == '_' || c == '-')) return 0;
    }
    return 1;
}

static int do_connect(int *out_fd, const char *host, const char *port) {
    struct addrinfo hints, *res = NULL, *ai;
    int rc, fd = -1;
    memset(&hints, 0, sizeof hints);
    hints.ai_family = AF_UNSPEC;
    hints.ai_socktype = SOCK_STREAM;
    rc = getaddrinfo(host, port, &hints, &res);
    if (rc != 0 || !res) return -1;
    for (ai = res; ai; ai = ai->ai_next) {
        struct pollfd pfd;
        int err = 0, flags;
        socklen_t elen = sizeof err;
        fd = socket(ai->ai_family, ai->ai_socktype, ai->ai_protocol);
        if (fd < 0) continue;
        flags = fcntl(fd, F_GETFL, 0);
        if (flags >= 0) fcntl(fd, F_SETFL, flags | O_NONBLOCK);
        rc = connect(fd, ai->ai_addr, ai->ai_addrlen);
        if (rc == 0) break;
        if (errno != EINPROGRESS) { close(fd); fd = -1; continue; }
        pfd.fd = fd;
        pfd.events = POLLOUT;
        pfd.revents = 0;
        if (poll(&pfd, 1, TB_REST_HDR_TIMEOUT) <= 0) { close(fd); fd = -1; continue; }
        if (getsockopt(fd, SOL_SOCKET, SO_ERROR, &err, &elen) != 0 || err != 0) {
            close(fd);
            fd = -1;
            continue;
        }
        break;
    }
    freeaddrinfo(res);
    if (fd < 0) return -1;
    *out_fd = fd;
    return 0;
}

static int do_handshake(SSL *ssl, int fd, const char *host) {
    if (SSL_set_tlsext_host_name(ssl, host) != 1) return -1;
    SSL_set_fd(ssl, fd);
    for (;;) {
        int rc = SSL_connect(ssl);
        int err = SSL_get_error(ssl, rc);
        if (rc == 1) return 0;
        if (err == SSL_ERROR_WANT_READ || err == SSL_ERROR_WANT_WRITE) {
            struct pollfd pfd;
            pfd.fd = fd;
            pfd.events = (short)(err == SSL_ERROR_WANT_READ ? POLLIN : POLLOUT);
            pfd.revents = 0;
            if (poll(&pfd, 1, TB_REST_HDR_TIMEOUT) <= 0) return -1;
            continue;
        }
        return -1;
    }
}

static int parse_headers(const char *buf, size_t len,
                         size_t *body_offset, int *content_length,
                         int *chunked) {
    const char *p = buf, *end = buf + len, *line_end = p;
    *content_length = -1;
    *chunked = 0;
    while (line_end < end && *line_end != '\r') line_end++;
    if (line_end - p < 12) return -1;
    if (strncmp(p, "HTTP/1.1 ", 9) != 0 && strncmp(p, "HTTP/1.0 ", 9) != 0) return -1;
    if (p[9] != '2') return -1;
    p = line_end + 2;
    while (p < end) {
        line_end = p;
        while (line_end < end && *line_end != '\r') line_end++;
        if (line_end == p) {
            /* Consume the blank line's CRLF; the caller located CRLFCRLF. */
            if (line_end + 1 >= end || line_end[0] != '\r' || line_end[1] != '\n') return -1;
            p = line_end + 2;
            break;
        }
        if (line_end - p >= 15 && strncasecmp(p, "Content-Length:", 15) == 0) {
            const char *v = p + 15;
            while (v < line_end && (*v == ' ' || *v == '\t')) v++;
            *content_length = atoi(v);
        } else if (line_end - p >= 18 &&
                   strncasecmp(p, "Transfer-Encoding:", 18) == 0) {
            const char *v = p + 18;
            while (v < line_end && (*v == ' ' || *v == '\t')) v++;
            if (line_end - v >= 7 && strncasecmp(v, "chunked", 7) == 0) {
                *chunked = 1;
            }
        }
        p = line_end + 2;
    }
    *body_offset = (size_t)(p - buf);
    return 0;
}

static int rest_get(tb_oanda_rest *rest, const char *path,
                    char *body, size_t body_cap, size_t *body_len) {
    char host[128], port[8];
    char req[768];
    int fd = -1, n, content_len = -1, chunked = 0;
    SSL_CTX *ctx = NULL;
    SSL *ssl = NULL;
    char *raw = NULL;
    size_t raw_len = 0;
    size_t body_off = 0;
    int ret = TB_BROKER_ERR_IO;

    *body_len = 0;
    if (parse_base(rest->base_url, host, sizeof host, port, sizeof port) != 0) {
        return TB_BROKER_ERR_ARG;
    }
    if (do_connect(&fd, host, port) != 0) return TB_BROKER_ERR_IO;

    ctx = SSL_CTX_new(TLS_client_method());
    if (!ctx) goto done;
    SSL_CTX_set_default_verify_paths(ctx);
    SSL_CTX_set_verify(ctx, SSL_VERIFY_PEER, NULL);
    ssl = SSL_new(ctx);
    if (!ssl) goto done;
    if (SSL_set1_host(ssl, host) != 1) goto done;
    if (do_handshake(ssl, fd, host) != 0) goto done;

    n = snprintf(req, sizeof req,
        "GET %s HTTP/1.1\r\n"
        "Host: %s\r\n"
        "Authorization: Bearer %s\r\n"
        "Accept-Datetime-Format: RFC3339\r\n"
        "Connection: close\r\n"
        "User-Agent: trading_bot/dev\r\n"
        "\r\n",
        path, host, rest->api_key);
    if (n < 0 || (size_t)n >= sizeof req) goto done;
    if (SSL_write(ssl, req, n) != n) goto done;

    raw = malloc(TB_REST_BUF);
    if (!raw) goto done;

    for (;;) {
        int r = SSL_read(ssl, raw + raw_len, (int)(TB_REST_BUF - raw_len));
        if (r > 0) {
            raw_len += (size_t)r;
            if (body_off == 0) {
                const char *sep = NULL;
                size_t i;
                for (i = 0; i + 3 < raw_len; ++i) {
                    if (raw[i] == '\r' && raw[i + 1] == '\n' &&
                        raw[i + 2] == '\r' && raw[i + 3] == '\n') {
                        sep = raw + i;
                        break;
                    }
                }
                if (sep) {
                    size_t hdr_len = (size_t)(sep - raw) + 4;
                    if (parse_headers(raw, hdr_len, &body_off,
                                      &content_len, &chunked) != 0) {
                        goto done;
                    }
                }
            }
            if (body_off > 0) {
                if (!chunked && content_len >= 0 &&
                    raw_len - body_off >= (size_t)content_len) {
                    break;
                }
            }
            if (raw_len >= TB_REST_BUF) goto done;
        } else {
            int err = SSL_get_error(ssl, r);
            if (err == SSL_ERROR_WANT_READ || err == SSL_ERROR_WANT_WRITE) {
                struct pollfd pfd;
                pfd.fd = fd;
                pfd.events = (short)(err == SSL_ERROR_WANT_READ ? POLLIN : POLLOUT);
                pfd.revents = 0;
                if (poll(&pfd, 1, TB_REST_HDR_TIMEOUT) <= 0) goto done;
                continue;
            }
            break;
        }
    }

    if (body_off == 0) goto done;
    {
        const char *b = raw + body_off;
        size_t blen = raw_len - body_off;
        if (chunked) {
            tb_chunk_decoder d;
            size_t consumed = 0;
            size_t written = 0;
            tb_chunk_decoder_init(&d);
            while (consumed < blen) {
                size_t w = 0;
                size_t c = tb_chunk_decoder_process(
                    &d, (const unsigned char *)b + consumed, blen - consumed,
                    (unsigned char *)body + written, body_cap - written, &w);
                consumed += c;
                written += w;
                if (c == 0 && w == 0) break;
                if (d.state == TB_CHUNK_DONE || d.state == TB_CHUNK_ERROR) break;
            }
            if (d.state != TB_CHUNK_DONE) goto done;
            *body_len = written;
        } else {
            size_t take = blen;
            if (content_len >= 0 && (size_t)content_len < take) {
                take = (size_t)content_len;
            }
            if (take > body_cap) take = body_cap;
            memcpy(body, b, take);
            *body_len = take;
        }
    }
    ret = TB_BROKER_OK;

done:
    if (raw) free(raw);
    if (ssl) { SSL_shutdown(ssl); SSL_free(ssl); }
    if (ctx) SSL_CTX_free(ctx);
    if (fd >= 0) close(fd);
    return ret;
}

tb_oanda_rest *tb_oanda_rest_create(const char *api_key, const char *base_url) {
    tb_oanda_rest *rest;
    if (!api_key || !*api_key || !base_url || strlen(api_key) >= TB_OANDA_REST_API_KEY_MAX ||
        strlen(base_url) >= TB_OANDA_REST_BASE_URL_MAX ||
        strpbrk(api_key, "\r\n") != NULL) return NULL;
    if (OPENSSL_init_ssl(0, NULL) != 1) return NULL;
    rest = calloc(1, sizeof *rest);
    if (!rest) return NULL;
    snprintf(rest->api_key, sizeof rest->api_key, "%s", api_key);
    snprintf(rest->base_url, sizeof rest->base_url, "%s", base_url);
    return rest;
}

void tb_oanda_rest_destroy(tb_oanda_rest *rest) {
    free(rest);
}

int tb_oanda_rest_candles(tb_oanda_rest *rest,
                          const char *account_id, const char *instrument,
                          tb_granularity gran,
                          int count, tb_bar *out, size_t max,
                          size_t *out_count) {
    char path[384];
    char *body;
    size_t body_len = 0;
    int rc;

    const char *code = tb_granularity_code(gran);
    if (!rest || !safe_path_token(account_id) || !safe_path_token(instrument) ||
        !code || !out || !out_count || max == 0) {
        return TB_BROKER_ERR_ARG;
    }
    *out_count = 0;
    if (count <= 0 || count > 500) return TB_BROKER_ERR_ARG;
    snprintf(path, sizeof path,
             "/v3/accounts/%s/instruments/%s/candles?granularity=%s&count=%d&price=M",
             account_id, instrument, code, count);

    body = malloc(TB_REST_BUF);
    if (!body) return TB_BROKER_ERR_IO;
    rc = rest_get(rest, path, body, TB_REST_BUF, &body_len);
    if (rc != TB_BROKER_OK) { free(body); return rc; }
    rc = tb_oanda_parse_candles(body, body_len, TB_BROKER_OANDA, instrument,
                                 gran, out, max, out_count);
    free(body);
    return rc;
}

int tb_oanda_rest_candles_range(tb_oanda_rest *rest,
                                const char *account_id, const char *instrument,
                                tb_granularity gran,
                                uint64_t from_ms, uint64_t to_ms,
                                tb_bar *out, size_t max, size_t *out_count) {
    char path[512];
    char from_buf[40], to_buf[40];
    char *body;
    size_t body_len = 0;
    int rc;

    const char *code = tb_granularity_code(gran);
    if (!rest || !safe_path_token(account_id) || !safe_path_token(instrument) ||
        !code || !out || !out_count || max == 0) {
        return TB_BROKER_ERR_ARG;
    }
    *out_count = 0;
    if (to_ms <= from_ms) return TB_BROKER_ERR_ARG;
    if (tb_json_ms_to_iso8601(from_ms, from_buf, sizeof from_buf) < 0) {
        return TB_BROKER_ERR_RANGE;
    }
    if (tb_json_ms_to_iso8601(to_ms, to_buf, sizeof to_buf) < 0) {
        return TB_BROKER_ERR_RANGE;
    }
    snprintf(path, sizeof path,
             "/v3/accounts/%s/instruments/%s/candles?granularity=%s&from=%s&to=%s&price=M&includeFirst=true",
             account_id, instrument, code, from_buf, to_buf);

    body = malloc(TB_REST_BUF);
    if (!body) return TB_BROKER_ERR_IO;
    rc = rest_get(rest, path, body, TB_REST_BUF, &body_len);
    if (rc != TB_BROKER_OK) { free(body); return rc; }
    rc = tb_oanda_parse_candles(body, body_len, TB_BROKER_OANDA, instrument,
                                 gran, out, max, out_count);
    if (rc == TB_BROKER_OK) {
        size_t in_i, out_i = 0;
        for (in_i = 0; in_i < *out_count; ++in_i) {
            if (out[in_i].open_ts_ms >= from_ms && out[in_i].open_ts_ms < to_ms) {
                if (out_i != in_i) out[out_i] = out[in_i];
                ++out_i;
            }
        }
        *out_count = out_i;
    }
    free(body);
    return rc;
}

int tb_oanda_rest_instruments(tb_oanda_rest *rest, const char *account_id,
                              tb_symbol_map_entry *out, size_t max,
                              size_t *out_count) {
    char path[256];
    char *body;
    size_t body_len = 0;
    int rc;
    size_t i, count = 0;

    if (!rest || !safe_path_token(account_id) || !out || !out_count || max == 0) {
        return TB_BROKER_ERR_ARG;
    }
    *out_count = 0;
    snprintf(path, sizeof path, "/v3/accounts/%s/instruments", account_id);

    body = malloc(TB_REST_BUF);
    if (!body) return TB_BROKER_ERR_IO;
    rc = rest_get(rest, path, body, TB_REST_BUF, &body_len);
    if (rc != TB_BROKER_OK) { free(body); return rc; }

    /* Find "instruments": [...] and iterate. */
    {
        size_t arr = 0;
        if (!tb_json_key_pos(body, body_len, 0, "instruments", &arr)) {
            free(body);
            return TB_BROKER_ERR_PARSE;
        }
        while (arr < body_len && body[arr] != '[') arr++;
        if (arr >= body_len) { free(body); return TB_BROKER_ERR_PARSE; }
        arr++;
        i = arr;
        while (i < body_len && count < max) {
            while (i < body_len && (body[i] == ' ' || body[i] == '\t' ||
                                    body[i] == '\n' || body[i] == '\r' ||
                                    body[i] == ',')) {
                i++;
            }
            if (i >= body_len || body[i] == ']') break;
            if (body[i] != '{') break;
            {
                size_t end = tb_json_find_matching(body, body_len, i, '{', '}');
                char name[TB_BROKER_SYMBOL_MAX];
                char internal[TB_BROKER_SYMBOL_MAX];
                size_t pos, k;
                int prec = 5;
                if (end >= body_len) break;

                if (tb_json_key_pos(body, end, i, "name", &pos) &&
                    tb_json_string_at(body, end, pos, name, sizeof name)) {
                    /* Strip underscores for the internal symbol. */
                    for (k = 0; k < strlen(name) && k + 1 < sizeof internal; ++k) {
                        if (name[k] != '_') internal[k] = name[k];
                        else internal[k] = name[k];
                    }
                    /* Compact view: remove underscores. */
                    {
                        size_t j = 0;
                        for (k = 0; k < strlen(name) && j + 1 < sizeof internal; ++k) {
                            if (name[k] != '_') internal[j++] = name[k];
                        }
                        internal[j] = '\0';
                    }
                    if (tb_json_key_pos(body, end, i, "displayPrecision", &pos)) {
                        double v;
                        if (tb_json_number_at(body, end, pos, &v) && v >= 0) {
                            prec = (int)v;
                        }
                    }
                    memset(&out[count], 0, sizeof out[count]);
                    snprintf(out[count].internal, sizeof out[count].internal,
                             "%s", internal);
                    snprintf(out[count].native, sizeof out[count].native,
                             "%s", name);
                    out[count].price_scale = (unsigned)prec;
                    count++;
                }
                i = end + 1;
            }
        }
    }

    *out_count = count;
    free(body);
    return TB_BROKER_OK;
}

#else /* !TB_HAVE_OPENSSL */

struct tb_oanda_rest { int unused; };

tb_oanda_rest *tb_oanda_rest_create(const char *api_key, const char *base_url) {
    (void)api_key;
    (void)base_url;
    return NULL;
}
void tb_oanda_rest_destroy(tb_oanda_rest *rest) { (void)rest; }
int tb_oanda_rest_candles(tb_oanda_rest *rest, const char *account_id,
                          const char *instrument, tb_granularity gran, int count,
                          tb_bar *out, size_t max, size_t *out_count) {
    (void)rest; (void)account_id; (void)instrument; (void)gran; (void)count;
    (void)out; (void)max; (void)out_count;
    return TB_BROKER_ERR_IO;
}
int tb_oanda_rest_candles_range(tb_oanda_rest *rest, const char *account_id,
                                const char *instrument, tb_granularity gran,
                                uint64_t from_ms, uint64_t to_ms,
                                tb_bar *out, size_t max, size_t *out_count) {
    (void)rest; (void)account_id; (void)instrument; (void)gran;
    (void)from_ms; (void)to_ms; (void)out; (void)max; (void)out_count;
    return TB_BROKER_ERR_IO;
}
int tb_oanda_rest_instruments(tb_oanda_rest *rest, const char *account_id,
                              tb_symbol_map_entry *out, size_t max,
                              size_t *out_count) {
    (void)rest; (void)account_id; (void)out; (void)max; (void)out_count;
    return TB_BROKER_ERR_IO;
}

#endif
