#ifndef TRADING_BOT_HTTP_CHUNK_H
#define TRADING_BOT_HTTP_CHUNK_H

#include <stddef.h>

typedef enum {
    TB_CHUNK_SIZE = 0,
    TB_CHUNK_DATA,
    TB_CHUNK_DATA_CR,
    TB_CHUNK_DATA_LF,
    TB_CHUNK_TRAILER,
    TB_CHUNK_DONE,
    TB_CHUNK_ERROR
} tb_chunk_state;

typedef struct {
    tb_chunk_state state;
    size_t chunk_remaining;
    size_t size_value;
    int saw_size_digit;
    int trailer_cr;
} tb_chunk_decoder;

void tb_chunk_decoder_init(tb_chunk_decoder *decoder);
size_t tb_chunk_decoder_process(tb_chunk_decoder *decoder,
                                const unsigned char *input, size_t input_len,
                                unsigned char *output, size_t output_cap,
                                size_t *written);

#endif
