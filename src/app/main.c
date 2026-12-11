#include "trading_bot/status.h"
#include <stdio.h>
#include <string.h>
int main(int argc, char **argv) {
    if (argc == 2 && strcmp(argv[1], "--status") == 0) {
        printf("%s\norders_authorized=%s\n", tb_release_status(),
               tb_orders_authorized() ? "true" : "false");
        return 0;
    }
    fprintf(stderr, "PRODUCTION_HOLD: no trading execution path; use --status\n");
    return 2;
}
