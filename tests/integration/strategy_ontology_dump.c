#include "trading_bot/strategy_ontology.h"

#include <stdio.h>

static int read_descriptor(tb_strategy *strategy) {
  unsigned long long broker, instrument, valid_from, valid_until, evidence;
  unsigned family, variant, timeframe, count;
  int polarity;
  if (scanf("%llu %llu %u %u %u %d %u",
            &broker, &instrument, &family, &variant, &timeframe,
            &polarity, &count) != 7) return 0;
  if (!strategy || count > TB_SO_MAX_PARAMS) return 0;
  *strategy = (tb_strategy){
    .broker_id = (uint64_t)broker,
    .instrument_id = (uint64_t)instrument,
    .family = family,
    .variant_mask = variant,
    .timeframe_minutes = timeframe,
    .polarity = polarity,
    .parameter_count = count
  };
  for (unsigned i = 0; i < TB_SO_MAX_PARAMS; i++) {
    if (scanf("%lf", &strategy->parameter[i]) != 1) return 0;
  }
  if (scanf("%llu %llu %llu", &valid_from, &valid_until, &evidence) != 3) return 0;
  strategy->valid_from = (uint64_t)valid_from;
  strategy->valid_until = (uint64_t)valid_until;
  strategy->evidence_id = (uint64_t)evidence;
  return 1;
}

static void print_descriptor(const tb_strategy *strategy) {
  tb_strategy_id id = {0};
  int ok = tb_so_identity(strategy, &id);
  printf("O %llu %llu %u %u %u %d %u %llu %llu %llu",
         (unsigned long long)strategy->broker_id,
         (unsigned long long)strategy->instrument_id,
         strategy->family, strategy->variant_mask,
         strategy->timeframe_minutes, strategy->polarity,
         strategy->parameter_count,
         (unsigned long long)strategy->valid_from,
         (unsigned long long)strategy->valid_until,
         (unsigned long long)strategy->evidence_id);
  for (unsigned i = 0; i < TB_SO_MAX_PARAMS; i++) {
    printf(" %.17g", strategy->parameter[i]);
  }
  if (ok) printf(" %016llx %016llx",
                 (unsigned long long)id.part0, (unsigned long long)id.part1);
  else printf(" invalid invalid");
  putchar('\n');
}

int main(void) {
  char command;
  while (scanf(" %c", &command) == 1) {
    if (command == 'V' || command == 'I' || command == 'A') {
      tb_strategy strategy;
      unsigned long long asof = 0;
      if (!read_descriptor(&strategy)) return 2;
      if (command == 'V') {
        printf("V %d\n", tb_so_validate(&strategy));
      } else if (command == 'I') {
        tb_strategy_id id = {0};
        int ok = tb_so_identity(&strategy, &id);
        printf("I %d %016llx %016llx\n", ok,
               (unsigned long long)id.part0, (unsigned long long)id.part1);
      } else {
        if (scanf("%llu", &asof) != 1) return 3;
        printf("A %d\n", tb_so_active(&strategy, (uint64_t)asof));
      }
    } else if (command == 'E' || command == 'N') {
      tb_strategy a, b;
      double tolerance = 0;
      if (command == 'E' && scanf("%lf", &tolerance) != 1) return 4;
      if (!read_descriptor(&a) || !read_descriptor(&b)) return 5;
      if (command == 'E') {
        printf("E %d\n", tb_so_equivalent(&a, &b, tolerance));
      } else {
        printf("N %d\n", tb_so_intersects(&a, &b));
      }
    } else if (command == 'Q') {
      unsigned long long asof = 0;
      double tolerance = 0;
      unsigned cap = 0, n = 0;
      if (scanf("%llu %lf %u %u", &asof, &tolerance, &cap, &n) != 4 || !n) return 6;
      tb_strategy input[32];
      if (n > 32) return 7;
      for (unsigned i = 0; i < n; i++) {
        if (!read_descriptor(&input[i])) return 8;
      }
      tb_strategy output[32];
      size_t required = 0;
      int ok = tb_so_deduplicate(input, n, (uint64_t)asof, tolerance, output, cap, &required);
      printf("Q %d %zu\n", ok, required);
      if (ok) for (size_t i = 0; i < required; i++) print_descriptor(&output[i]);
    } else {
      return 9;
    }
  }
  return ferror(stdin) || fflush(stdout) ? 10 : 0;
}
