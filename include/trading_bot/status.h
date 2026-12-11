#ifndef TRADING_BOT_STATUS_H
#define TRADING_BOT_STATUS_H
/* Stable release boundary: no broker or order authority in this release. */
const char *tb_release_status(void);
int tb_orders_authorized(void);
#endif
