#include "trading_bot/calendar_observation.h"

#include <math.h>
#include <stdio.h>

static tb_cal_observer observer;

static tb_bar bar(uint64_t t)
{
  double close = 100.0 + 0.001 * (double)t + 0.05 * sin(0.13 * (double)t);
  return (tb_bar){t, close - 0.004, close + 0.006, close - 0.006, close};
}

static int feed(uint64_t first, uint64_t last)
{
  for (uint64_t t = first; t <= last; t++)
    if (!tb_cal_observer_push(&observer, bar(t), t)) return 0;
  return 1;
}

static int emit(uint64_t origin)
{
  tb_cal_packet packet;
  unsigned char wire[TB_CAL_RATIO_BYTES];
  if (!tb_cal_observer_packet(&observer, 50, &packet) ||
      packet.ratios.origin != origin ||
      !tb_cal_pack(&packet, wire, sizeof wire))
    return 0;
  return fwrite(wire, 1, sizeof wire, stdout) == sizeof wire;
}

int main(void)
{
  const tb_open_interval sessions[] = {
    {0, 12000}, {13000, 30000}, {31000, 50000}
  };
  if (!tb_cal_observer_init(&observer, sessions, 3, 0, 50000, 31)) return 2;

  if (!feed(1, 12000) || !emit(12000)) return 3;
  if (!feed(13001, 13440) || !emit(13440)) return 4;
  if (!feed(13441, 13441) || !emit(13441)) return 5;

  /* Deliberately omit 13442: the next open bar resets recursive state. */
  if (!feed(13443, 25680) || !emit(25680)) return 6;
  if (!feed(25681, 25681) || !emit(25681)) return 7;
  if (!feed(25682, 30000)) return 8;

  if (!feed(31001, 31440) || !emit(31440)) return 9;
  if (!feed(31441, 31441) || !emit(31441)) return 10;
  return fflush(stdout) ? 11 : 0;
}
