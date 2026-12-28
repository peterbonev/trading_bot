#include "trading_bot/http_chunk.h"

#include <stdio.h>
#include <string.h>

#define CHECK(x) do { if (!(x)) { \
    fprintf(stderr, "FAIL line %d: %s\n", __LINE__, #x); return 1; } } while (0)

int main(void) {
    const unsigned char in[] = "4\r\nWiki\r\n5\r\npedia\r\n0\r\n\r\n";
    unsigned char out[32];
    size_t consumed, written;
    tb_chunk_decoder d;
    tb_chunk_decoder_init(&d);
    consumed = tb_chunk_decoder_process(&d, in, sizeof in - 1, out,
                                        sizeof out, &written);
    CHECK(consumed == sizeof in - 1);
    CHECK(written == 9);
    CHECK(memcmp(out, "Wikipedia", 9) == 0);
    CHECK(d.state == TB_CHUNK_DONE);
    puts("http_chunk PASS");
    return 0;
}
