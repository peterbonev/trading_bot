#include "trading_bot/http_chunk.h"

void tb_chunk_decoder_init(tb_chunk_decoder *d) {
    if (!d) return;
    d->state = TB_CHUNK_SIZE;
    d->chunk_remaining = 0;
    d->size_value = 0;
    d->saw_size_digit = 0;
    d->trailer_cr = 0;
}

size_t tb_chunk_decoder_process(tb_chunk_decoder *d,
                                const unsigned char *in, size_t n,
                                unsigned char *out, size_t cap,
                                size_t *written) {
    size_t i = 0, w = 0;
    if (written) *written = 0;
    if (!d || (!in && n) || (!out && cap) || !written) return 0;
    while (i < n && d->state != TB_CHUNK_DONE && d->state != TB_CHUNK_ERROR) {
        unsigned char c = in[i];
        if (d->state == TB_CHUNK_SIZE) {
            if (c >= '0' && c <= '9') {
                if (d->size_value > ((size_t)-1 - 15) / 16) { d->state = TB_CHUNK_ERROR; break; }
                d->size_value = d->size_value * 16 + (size_t)(c - '0');
                d->saw_size_digit = 1;
                i++;
            } else if (c >= 'a' && c <= 'f') {
                d->size_value = d->size_value * 16 + (size_t)(c - 'a' + 10);
                d->saw_size_digit = 1;
                i++;
            } else if (c >= 'A' && c <= 'F') {
                d->size_value = d->size_value * 16 + (size_t)(c - 'A' + 10);
                d->saw_size_digit = 1;
                i++;
            } else if (c == ';') {
                while (i < n && in[i] != '\n') i++;
            } else if (c == '\r') {
                i++;
            } else if (c == '\n' && d->saw_size_digit) {
                i++;
                d->chunk_remaining = d->size_value;
                d->size_value = 0;
                d->saw_size_digit = 0;
                d->state = d->chunk_remaining ? TB_CHUNK_DATA : TB_CHUNK_TRAILER;
            } else {
                d->state = TB_CHUNK_ERROR;
            }
        } else if (d->state == TB_CHUNK_DATA) {
            size_t take = d->chunk_remaining;
            if (take > n - i) take = n - i;
            if (take > cap - w) take = cap - w;
            if (take == 0) break;
            for (size_t k = 0; k < take; ++k) out[w + k] = in[i + k];
            i += take; w += take; d->chunk_remaining -= take;
            if (d->chunk_remaining == 0) d->state = TB_CHUNK_DATA_CR;
        } else if (d->state == TB_CHUNK_DATA_CR) {
            if (c != '\r') { d->state = TB_CHUNK_ERROR; break; }
            d->state = TB_CHUNK_DATA_LF; i++;
        } else if (d->state == TB_CHUNK_DATA_LF) {
            if (c != '\n') { d->state = TB_CHUNK_ERROR; break; }
            d->state = TB_CHUNK_SIZE; i++;
        } else if (d->state == TB_CHUNK_TRAILER) {
            if (d->trailer_cr && c == '\n') { d->state = TB_CHUNK_DONE; i++; }
            else { d->trailer_cr = c == '\r'; i++; }
        }
    }
    *written = w;
    return i;
}
