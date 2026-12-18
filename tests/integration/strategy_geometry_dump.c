#include "trading_bot/strategy_geometry.h"

#include <stdio.h>

int main(void)
{
  char kind;
  while (scanf(" %c", &kind) == 1)
  {
    if (kind == 'H')
    {
      tb_swing_point p[5];
      double tolerance;
      unsigned long long at[5], valid_until;
      if (scanf("%lf %llu %lf %llu %lf %llu %lf %llu %lf %llu %lf %llu",
                &p[0].price, &at[0], &p[1].price, &at[1],
                &p[2].price, &at[2], &p[3].price, &at[3],
                &p[4].price, &at[4],
                &tolerance, &valid_until) != 12)
        return 2;
      for (unsigned i = 0; i < 5; i++) p[i].at = (uint64_t)at[i];
      tb_harmonic_match m;
      int ok = tb_harmonic_evaluate(p, tolerance, (uint64_t)valid_until, &m);
      printf("H %d %u %d %llu %llu %.17g %.17g %.17g %.17g\n",
             ok, m.pattern_mask, m.direction,
             (unsigned long long)m.valid_from,
             (unsigned long long)m.valid_until,
             m.ratio[0], m.ratio[1], m.ratio[2], m.ratio[3]);
    }
    else
    {
      double origin_price, terminus_price, ratio;
      unsigned long long origin_at, terminus_at, valid_until;
      if ((kind != 'R' && kind != 'E') ||
          scanf("%lf %llu %lf %llu %lf %llu",
                &origin_price, &origin_at, &terminus_price, &terminus_at,
                &ratio, &valid_until) != 6)
        return 3;
      tb_swing_point origin = {origin_price, (uint64_t)origin_at};
      tb_swing_point terminus = {terminus_price, (uint64_t)terminus_at};
      tb_fib_level level;
      int ok = kind == 'R' ?
        tb_fib_retracement(&origin, &terminus, ratio, valid_until, &level) :
        tb_fib_extension(&origin, &terminus, ratio, valid_until, &level);
      printf("%c %d %d %.17g %.17g %llu %llu\n", kind, ok, level.direction,
             level.level, level.ratio,
             (unsigned long long)level.valid_from,
             (unsigned long long)level.valid_until);
    }
  }
  return ferror(stdin) || fflush(stdout) ? 4 : 0;
}
