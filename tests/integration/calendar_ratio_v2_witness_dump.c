#include "trading_bot/calendar_observation.h"

#include <math.h>
#include <stdio.h>
#include <string.h>

_Static_assert(TB_CAL_RATIO_BYTES == 18112u, "TBRATIO2 witness size changed");

static const uint64_t steps[TB_FRAMES] = {1, 5, 15, 30, 60, 240};

static void packet(tb_cal_packet *p, uint64_t origin, unsigned reopened,
                   unsigned dense)
{
  *p = (tb_cal_packet){0};
  p->ratios.origin = origin;
  p->ratios.version = TB_CAL_RATIO_VERSION;
  p->ratios.trailing.origin = origin;
  p->ratios.trailing.version = 2;
  p->ratios.trailing.window = 240;
  p->ratios.trailing.n = TB_OBS_FEATURES;

  for (unsigned f = 0; f < TB_FRAMES; f++)
  {
    tb_ratio_frame *frame = &p->ratios.frame[f];
    frame->mask = dense ? (UINT64_C(1) << 55) - 1 :
        UINT64_C(1) | (UINT64_C(1) << 1) | (UINT64_C(1) << 54);
    frame->v[0] = (double)(origin % steps[f]) / (double)steps[f];
    if (dense)
    {
      for (unsigned i = 1; i < TB_RATIO_WIDTH; i++)
        frame->v[i] = 100.0 * (double)(f + 1) + (double)i + 0.125;
      /* Native must canonicalize caller-supplied negative zero. */
      frame->v[54] = -0.0;
    }
    else
    {
      frame->v[1] = 12.25 + (double)f + (reopened ? 3.5 : 0.0);
      frame->v[54] = 0.75 + (double)f + (reopened ? 2.0 : 0.0);
    }
  }

  const double tag = reopened ? 2.0 : 0.0;
  for (unsigned i = 0; i < TB_OBS_FEATURES; i++)
  {
    if (i % 6 < 2)
      p->ratios.trailing.v[i] = -1.0 - (double)(i % 17) / 4.0 - tag;
    else
      p->ratios.trailing.v[i] = 1.0 + (double)(i % 29) / 8.0 + tag;
    if (i == 1)
      p->ratios.trailing.v[i] = -0.0;
  }

  p->calendar_id = 17;
  p->dependency_start = 1;
  p->resets = 0;
  if (reopened)
  {
    p->closures = 1;
    p->reopened = 60010;
    p->closed_minutes = 6;
    p->closure_jump_bps = -12.5;
    p->run_minutes = origin - p->reopened + 1;
    /* 60,002 bars observed through origin 60,003, then 241 after reopen. */
    p->count[0] = 60002u + p->run_minutes;
  }
  else
  {
    p->run_minutes = origin - p->dependency_start;
    p->count[0] = p->run_minutes;
  }
  for (unsigned f = 1; f < TB_FRAMES; f++)
    p->count[f] = 50;
  for (unsigned f = 0; f < TB_FRAMES; f++)
    p->elapsed[f] = steps[f];
}

static int same(const tb_cal_packet *a, const tb_cal_packet *b)
{
  if (a->ratios.origin != b->ratios.origin ||
      a->ratios.version != b->ratios.version ||
      a->ratios.trailing.origin != b->ratios.trailing.origin ||
      a->ratios.trailing.version != b->ratios.trailing.version ||
      a->ratios.trailing.window != b->ratios.trailing.window ||
      a->ratios.trailing.n != b->ratios.trailing.n ||
      a->calendar_id != b->calendar_id ||
      a->dependency_start != b->dependency_start ||
      a->run_minutes != b->run_minutes || a->closures != b->closures ||
      a->resets != b->resets || a->reopened != b->reopened ||
      a->closed_minutes != b->closed_minutes ||
      a->closure_jump_bps != b->closure_jump_bps)
    return 0;
  for (unsigned f = 0; f < TB_FRAMES; f++)
  {
    if (a->ratios.frame[f].mask != b->ratios.frame[f].mask ||
        a->count[f] != b->count[f] || a->elapsed[f] != b->elapsed[f])
      return 0;
    for (unsigned i = 0; i < TB_RATIO_WIDTH; i++)
      if (a->ratios.frame[f].v[i] != b->ratios.frame[f].v[i])
        return 0;
  }
  for (unsigned i = 0; i < TB_OBS_FEATURES; i++)
    if (a->ratios.trailing.v[i] != b->ratios.trailing.v[i])
      return 0;
  return 1;
}

static int emit(const tb_cal_packet *p)
{
  unsigned char wire[TB_CAL_RATIO_BYTES], roundtrip[TB_CAL_RATIO_BYTES];
  tb_cal_packet decoded;
  if (!tb_cal_pack(p, wire, sizeof wire) ||
      !tb_cal_unpack(wire, sizeof wire, &decoded) || !same(p, &decoded) ||
      !tb_cal_pack(&decoded, roundtrip, sizeof roundtrip) ||
      memcmp(wire, roundtrip, sizeof wire) != 0)
    return 0;
  return fwrite(wire, 1, sizeof wire, stdout) == sizeof wire;
}

static void raw64(unsigned char *p, uint64_t x)
{
  for (unsigned i = 0; i < 8; i++)
    p[i] = (unsigned char)(x >> (8 * i));
}

static uint64_t get64(const unsigned char *p)
{
  uint64_t x = 0;
  for (unsigned i = 0; i < 8; i++)
    x |= (uint64_t)p[i] << (8 * i);
  return x;
}

static void raw_double(unsigned char *p, double value)
{
  uint64_t bits;
  memcpy(&bits, &value, sizeof bits);
  raw64(p, bits);
}

static int rejections(const tb_cal_packet *valid, const unsigned char *wire)
{
  unsigned char mutated[TB_CAL_RATIO_BYTES], out[TB_CAL_RATIO_BYTES];
  tb_cal_packet decoded, bad;
  const size_t frame0_values = 56u;
  const size_t trailing = 48u + TB_FRAMES * (8u + 8u * TB_RATIO_WIDTH);

  memcpy(mutated, wire, sizeof mutated); mutated[0] ^= 1u;
  if (tb_cal_unpack(mutated, sizeof mutated, &decoded)) return 0;
  memcpy(mutated, wire, sizeof mutated); raw64(mutated + 16, 1u);
  if (tb_cal_unpack(mutated, sizeof mutated, &decoded)) return 0;
  memcpy(mutated, wire, sizeof mutated);
  raw64(mutated + 48, get64(mutated + 48) | (UINT64_C(1) << 55));
  if (tb_cal_unpack(mutated, sizeof mutated, &decoded)) return 0;
  memcpy(mutated, wire, sizeof mutated); raw_double(mutated + frame0_values, 0.5);
  if (tb_cal_unpack(mutated, sizeof mutated, &decoded)) return 0;
  memcpy(mutated, wire, sizeof mutated); raw_double(mutated + frame0_values + 16, 1.0);
  if (tb_cal_unpack(mutated, sizeof mutated, &decoded)) return 0;
  memcpy(mutated, wire, sizeof mutated);
  raw64(mutated + frame0_values + 54 * 8, UINT64_C(1) << 63);
  if (tb_cal_unpack(mutated, sizeof mutated, &decoded)) return 0;
  memcpy(mutated, wire, sizeof mutated); raw_double(mutated + trailing + 16, -1.0);
  if (tb_cal_unpack(mutated, sizeof mutated, &decoded)) return 0;
  memcpy(mutated, wire, sizeof mutated); raw64(mutated + TB_RATIO_WIRE_BYTES, 0u);
  if (tb_cal_unpack(mutated, sizeof mutated, &decoded)) return 0;
  memcpy(mutated, wire, sizeof mutated);
  raw64(mutated + TB_RATIO_WIRE_BYTES + 56, UINT64_C(1) << 63);
  if (tb_cal_unpack(mutated, sizeof mutated, &decoded)) return 0;
  memcpy(mutated, wire, sizeof mutated); raw64(mutated + trailing, UINT64_C(1) << 63);
  if (tb_cal_unpack(mutated, sizeof mutated, &decoded)) return 0;

  memset(out, 0xa5, sizeof out); bad = *valid; bad.calendar_id = 0;
  if (tb_cal_pack(&bad, out, sizeof out) || out[0] != 0xa5) return 0;
  memset(out, 0xa5, sizeof out); bad = *valid; bad.closure_jump_bps = NAN;
  if (tb_cal_pack(&bad, out, sizeof out) || out[0] != 0xa5) return 0;
  memset(out, 0xa5, sizeof out); bad = *valid; bad.ratios.frame[0].v[0] = 0.5;
  if (tb_cal_pack(&bad, out, sizeof out) || out[0] != 0xa5) return 0;
  memset(out, 0xa5, sizeof out); bad = *valid; bad.ratios.frame[0].mask |= UINT64_C(1) << 55;
  if (tb_cal_pack(&bad, out, sizeof out) || out[0] != 0xa5) return 0;
  memset(out, 0xa5, sizeof out); bad = *valid; bad.count[5] = 49;
  if (tb_cal_pack(&bad, out, sizeof out) || out[0] != 0xa5) return 0;
  memset(out, 0xa5, sizeof out); bad = *valid; bad.elapsed[0] = 2;
  if (tb_cal_pack(&bad, out, sizeof out) || out[0] != 0xa5) return 0;
  return 1;
}

int main(void)
{
  tb_cal_packet sparse, dense, reopened;
  unsigned char wire[TB_CAL_RATIO_BYTES], zero_jump_wire[TB_CAL_RATIO_BYTES];
  tb_cal_packet zero_jump;
  packet(&sparse, 60002, 0, 0);
  packet(&dense, 60003, 0, 1);
  packet(&reopened, 60250, 1, 0);
  if (!tb_cal_pack(&sparse, wire, sizeof wire) || !rejections(&sparse, wire)) return 2;
  zero_jump = reopened; zero_jump.closure_jump_bps = -0.0;
  if (!tb_cal_pack(&zero_jump, zero_jump_wire, sizeof zero_jump_wire) ||
      get64(zero_jump_wire + TB_RATIO_WIRE_BYTES + 56) != 0) return 4;
  return emit(&sparse) && emit(&dense) && emit(&reopened) &&
         !fflush(stdout) ? 0 : 3;
}
