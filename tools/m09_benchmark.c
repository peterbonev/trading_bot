#define _POSIX_C_SOURCE 200809L
#include "trading_bot/causal_pivot.h"
#include "trading_bot/causal_statistics.h"
#include "trading_bot/elliott_wave.h"
#include "trading_bot/shadow_service.h"
#include "trading_bot/strategy_geometry.h"
#include "trading_bot/strategy_ontology.h"

#include <fcntl.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <time.h>
#include <unistd.h>

static uint64_t now_ns(void) {
  struct timespec ts;
  clock_gettime(CLOCK_MONOTONIC, &ts);
  return (uint64_t)ts.tv_sec * UINT64_C(1000000000) + (uint64_t)ts.tv_nsec;
}

static int compare_double(const void *a, const void *b) {
  double x = *(const double *)a, y = *(const double *)b;
  return (x > y) - (x < y);
}

typedef struct {
  const char *name;
  size_t samples;
  double p50_ms, p95_ms, p99_ms, max_ms, ops_per_second;
  double budget_p99_ms;
  int pass;
} metric;

static metric summarize(const char *name, const double *raw, size_t n,
                        double budget_p99_ms, double elapsed_seconds) {
  double *values = malloc(n * sizeof *values);
  if (!values) {
    metric failed = {name, n, 0, 0, 0, 0, 0, budget_p99_ms, 0};
    return failed;
  }
  memcpy(values, raw, n * sizeof *values);
  qsort(values, n, sizeof *values, compare_double);
  size_t i50 = (size_t)(.50 * (double)(n - 1));
  size_t i95 = (size_t)(.95 * (double)(n - 1));
  size_t i99 = (size_t)(.99 * (double)(n - 1));
  metric result = {
    .name = name, .samples = n,
    .p50_ms = values[i50] * 1000.0,
    .p95_ms = values[i95] * 1000.0,
    .p99_ms = values[i99] * 1000.0,
    .max_ms = values[n - 1] * 1000.0,
    .ops_per_second = elapsed_seconds > 0 ? (double)n / elapsed_seconds : 0,
    .budget_p99_ms = budget_p99_ms,
    .pass = values[i99] * 1000.0 <= budget_p99_ms
  };
  free(values);
  return result;
}

#define TIME_CALL(index, expression) do { \
  uint64_t start = now_ns(); \
  expression; \
  samples[index] = (double)(now_ns() - start) / 1e9; \
} while (0)

static void print_metric(const metric *m, int *first) {
  if (!*first) putchar(',');
  *first = 0;
  printf("{\"name\":\"%s\",\"samples\":%zu,\"p50_ms\":%.9g,"
         "\"p95_ms\":%.9g,\"p99_ms\":%.9g,\"max_ms\":%.9g,"
         "\"ops_per_second\":%.9g,\"budget_p99_ms\":%.9g,\"pass\":%s}",
         m->name, m->samples, m->p50_ms, m->p95_ms, m->p99_ms, m->max_ms,
         m->ops_per_second, m->budget_p99_ms, m->pass ? "true" : "false");
}

static void cpu_model(char out[160]) {
  memset(out, 0, 160);
  FILE *fp = fopen("/proc/cpuinfo", "r");
  char line[256];
  while (fp && fgets(line, sizeof line, fp)) {
    if (!strncmp(line, "model name", 10)) {
      char *colon = strchr(line, ':');
      if (colon) {
        colon++;
        while (*colon == ' ' || *colon == '\t') colon++;
        size_t n = strcspn(colon, "\r\n");
        if (n > 159) n = 159;
        memcpy(out, colon, n);
        out[n] = 0;
      }
      break;
    }
  }
  if (fp) fclose(fp);
  if (!out[0]) strcpy(out, "unknown");
}

static metric benchmark_harmonic(void) {
  const double p[5] = {200, 300, 238.2, 287.64, 221.4};
  tb_swing_point points[5];
  for (unsigned i = 0; i < 5; i++) points[i] = (tb_swing_point){p[i], 1000 + i * 10};
  const size_t n = 20000;
  double *samples = calloc(n, sizeof *samples);
  uint64_t start = now_ns();
  int ok = 1;
  for (size_t i = 0; i < n; i++) {
    tb_harmonic_match match;
    TIME_CALL(i, ok &= tb_harmonic_evaluate(points, .01, 2000, &match));
  }
  double elapsed = (double)(now_ns() - start) / 1e9;
  metric result = summarize("harmonic_evaluate", samples, n, 1.0, elapsed);
  free(samples);
  return ok ? result : (metric){.name = "harmonic_evaluate", .pass = 0};
}

static metric benchmark_elliott(void) {
  const double p[6] = {200, 210, 208, 224, 220.8, 232.8};
  tb_confirmed_pivot points[6];
  for (unsigned i = 0; i < 6; i++) {
    points[i] = (tb_confirmed_pivot){p[i], 1000 + i * 10u, 1005 + i * 10u,
                                     i & 1u ? 1 : -1};
  }
  const size_t n = 20000;
  double *samples = calloc(n, sizeof *samples);
  uint64_t start = now_ns();
  int ok = 1;
  for (size_t i = 0; i < n; i++) {
    tb_elliott_match match;
    TIME_CALL(i, ok &= tb_elliott_evaluate(points, 1100, 1200, &match));
  }
  double elapsed = (double)(now_ns() - start) / 1e9;
  metric result = summarize("elliott_evaluate", samples, n, 1.0, elapsed);
  free(samples);
  return ok ? result : (metric){.name = "elliott_evaluate", .pass = 0};
}

static metric benchmark_pivot(void) {
  tb_pivot_state state;
  if (!tb_pivot_state_init(&state, 1)) return (metric){.name = "causal_pivot_push"};
  const size_t n = 100000;
  double *samples = calloc(n, sizeof *samples);
  uint64_t start = now_ns();
  int ok = 1;
  for (size_t i = 0; i < n; i++) {
    double high = 103.0 + (double)(i & 1u) * .01;
    double low = 97.0 - (double)(i & 1u) * .01;
    tb_bar bar = {(uint64_t)i + 1u, 100.0, high, low, 100.0};
    tb_pivot_update update;
    TIME_CALL(i, ok &= tb_pivot_push(&state, bar, bar.t, &update));
  }
  double elapsed = (double)(now_ns() - start) / 1e9;
  metric result = summarize("causal_pivot_push", samples, n, .1, elapsed);
  free(samples);
  return ok ? result : (metric){.name = "causal_pivot_push", .pass = 0};
}

static void descriptor_base(tb_strategy *strategy, uint64_t instrument) {
  memset(strategy, 0, sizeof *strategy);
  strategy->broker_id = 1;
  strategy->instrument_id = instrument;
  strategy->family = TB_SF_FIBONACCI;
  strategy->variant_mask = TB_SO_FIB_RETRACEMENT;
  strategy->timeframe_minutes = 15;
  strategy->polarity = 1;
  strategy->parameter_count = 1;
  strategy->parameter[0] = .618;
  strategy->valid_from = 200;
  strategy->valid_until = 2000;
  strategy->evidence_id = 10 + instrument;
}

static metric benchmark_ontology(void) {
  tb_strategy input[7], output[7];
  for (unsigned i = 0; i < 7; i++) descriptor_base(&input[i], 20 + (i % 2));
  const size_t n = 20000;
  double *samples = calloc(n, sizeof *samples);
  uint64_t start = now_ns();
  int ok = 1;
  for (size_t i = 0; i < n; i++) {
    size_t required = 0;
    TIME_CALL(i, ok &= tb_so_deduplicate(input, 7, 500, .01, output, 7, &required));
  }
  double elapsed = (double)(now_ns() - start) / 1e9;
  metric result = summarize("strategy_ontology_dedup", samples, n, .1, elapsed);
  free(samples);
  return ok ? result : (metric){.name = "strategy_ontology_dedup", .pass = 0};
}

static metric benchmark_correlation(void) {
  uint64_t at[60];
  double x[60], y[60];
  x[0] = y[0] = 100;
  at[0] = 5;
  for (unsigned i = 0; i < 59; i++) {
    double common = .004 * sin((double)i * .73) + .002 * cos((double)i * .19);
    x[i + 1] = x[i] * exp(common);
    y[i + 1] = y[i] * exp(.8 * common + .001 * sin((double)i * 1.17));
    at[i + 1] = at[i] + 5;
  }
  const size_t n = 10000;
  double *samples = calloc(n, sizeof *samples);
  uint64_t start = now_ns();
  int ok = 1;
  for (size_t i = 0; i < n; i++) {
    tb_correlation_result result;
    TIME_CALL(i, ok &= tb_correlation_evaluate(at, x, y, 60, at[59], 5,
                                                1.959963984540054, &result));
  }
  double elapsed = (double)(now_ns() - start) / 1e9;
  metric metric_result = summarize("correlation_evaluate", samples, n, 1.0, elapsed);
  free(samples);
  return ok ? metric_result : (metric){.name = "correlation_evaluate", .pass = 0};
}

static void pair_fixture(uint64_t at[120], double x[120], double y[120]) {
  uint64_t state = UINT64_C(123456789);
  double walk_x = 0, residual = 0;
  for (unsigned i = 0; i < 120; i++) {
    state = state * UINT64_C(6364136223846793005) + UINT64_C(1442695040888963407);
    walk_x += .004 * ((double)(state >> 11) / 9007199254740992.0 - .5);
    state = state * UINT64_C(6364136223846793005) + UINT64_C(1442695040888963407);
    residual = .55 * residual + .0015 * ((double)(state >> 11) / 9007199254740992.0 - .5);
    at[i] = (uint64_t)(i + 1u) * 15u;
    x[i] = exp(4.6 + walk_x);
    y[i] = exp(.3 + .8 * walk_x + residual);
  }
}

static metric benchmark_cointegration(void) {
  uint64_t at[120];
  double x[120], y[120];
  pair_fixture(at, x, y);
  const size_t n = 2000;
  double *samples = calloc(n, sizeof *samples);
  uint64_t start = now_ns();
  int ok = 1;
  for (size_t i = 0; i < n; i++) {
    tb_cointegration_result result;
    TIME_CALL(i, ok &= tb_cointegration_evaluate(at, x, y, 120, at[119], 15, 0, -3.0, &result));
  }
  double elapsed = (double)(now_ns() - start) / 1e9;
  metric result = summarize("cointegration_evaluate", samples, n, 10.0, elapsed);
  free(samples);
  return ok ? result : (metric){.name = "cointegration_evaluate", .pass = 0};
}

static metric benchmark_observer(void) {
  static tb_observer observer;
  for (uint64_t t = 1; t <= 14400; t++) {
    double close = 100 + .001 * (double)t + .05 * sin((double)t * .17);
    tb_bar bar = {t, close - .01, close + .02, close - .02, close};
    if (!tb_observer_push(&observer, bar, t)) return (metric){.name = "observer_snapshot"};
  }
  const size_t n = 20000;
  double *samples = calloc(n, sizeof *samples);
  uint64_t start = now_ns();
  int ok = 1;
  for (size_t i = 0; i < n; i++) {
    a4b_snapshot snapshot;
    TIME_CALL(i, ok &= tb_observed_snapshot(&observer, 20, &snapshot));
  }
  double elapsed = (double)(now_ns() - start) / 1e9;
  metric result = summarize("observer_snapshot", samples, n, 1.0, elapsed);
  free(samples);
  return ok ? result : (metric){.name = "observer_snapshot", .pass = 0};
}

static metric benchmark_shadow_service(void) {
  const size_t n = 20;
  double *samples = calloc(n, sizeof *samples);
  uint64_t start = now_ns();
  int ok = 1;
  for (size_t i = 0; i < n; i++) {
    tb_shadow_service_record record;
    TIME_CALL(i, ok &= tb_shadow_service_self_test(&record) == TB_SHADOW_ALLOWED);
  }
  double elapsed = (double)(now_ns() - start) / 1e9;
  metric result = summarize("shadow_service_pipeline", samples, n, 50.0, elapsed);
  free(samples);
  return ok ? result : (metric){.name = "shadow_service_pipeline", .pass = 0};
}

static metric benchmark_journal(size_t pairs) {
  char directory[] = "/tmp/tbm09j-XXXXXX";
  if (!mkdtemp(directory)) return (metric){.name = "durable_journal_pair"};
  int dirfd = open(directory, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
  a4j journal;
  if (dirfd < 0 || !a4j_open(&journal, dirfd, 1)) {
    if (dirfd >= 0) close(dirfd);
    return (metric){.name = "durable_journal_pair"};
  }
  double *samples = calloc(pairs, sizeof *samples);
  unsigned char fingerprint[32];
  for (unsigned i = 0; i < 32; i++) fingerprint[i] = (unsigned char)(i + 1u);
  uint64_t start = now_ns();
  int ok = 1;
  for (size_t i = 0; i < pairs; i++) {
    uint64_t id = (uint64_t)i + 1u;
    TIME_CALL(i, ok &= a4j_propose(&journal, id, id * 2u, fingerprint) &&
                    a4j_settle(&journal, id, id, id * 2u + 1u, .001));
  }
  double elapsed = (double)(now_ns() - start) / 1e9;
  a4j_close(&journal);
  unlinkat(dirfd, "a4_settlement.jrn", 0);
  close(dirfd);
  rmdir(directory);
  metric result = summarize("durable_journal_pair", samples, pairs, 50.0, elapsed);
  free(samples);
  return ok ? result : (metric){.name = "durable_journal_pair", .pass = 0};
}

int main(int argc, char **argv) {
  size_t journal_pairs = 64;
  if (argc == 3 && !strcmp(argv[1], "--journal-pairs")) {
    char *end = NULL;
    unsigned long value = strtoul(argv[2], &end, 10);
    if (!end || *end || value < 1 || value > 128) {
      fprintf(stderr, "invalid --journal-pairs\n");
      return 2;
    }
    journal_pairs = (size_t)value;
  } else if (argc != 1) {
    fprintf(stderr, "usage: m09_benchmark [--journal-pairs N]\n");
    return 2;
  }

  metric metrics[8];
  metrics[0] = benchmark_harmonic();
  metrics[1] = benchmark_elliott();
  metrics[2] = benchmark_pivot();
  metrics[3] = benchmark_ontology();
  metrics[4] = benchmark_correlation();
  metrics[5] = benchmark_cointegration();
  metrics[6] = benchmark_observer();
  metrics[7] = benchmark_journal(journal_pairs);
  metric shadow = benchmark_shadow_service();

  int all_pass = 1;
  for (unsigned i = 0; i < 8; i++) all_pass &= metrics[i].pass;
  all_pass &= shadow.pass;
  struct rusage usage;
  getrusage(RUSAGE_SELF, &usage);
  char cpu[160];
  cpu_model(cpu);
  int cpu_target = strstr(cpu, "Ryzen 7 5700U") != NULL;
  for (size_t i = 0; cpu[i]; i++) if (cpu[i] == '"' || cpu[i] == '\\') cpu[i] = ' ';

  printf("{\"schema\":\"TBM09BENCH01\",\"status\":\"%s\","
         "\"physical_hardware_qualified\":false,\"target_cpu_match\":%s,"
         "\"cpu_model\":\"%s\",\"max_rss_kib\":%ld,"
         "\"physical_storage_verified\":false,"
         "\"policy_note\":\"component budgets are research defaults; operator must approve release budgets on Ryzen 7 5700U and physical SSD\","
         "\"metrics\":[",
         all_pass ? "COMPONENT_PASS" : "COMPONENT_FAIL",
         cpu_target ? "true" : "false", cpu, usage.ru_maxrss);
  int first = 1;
  for (unsigned i = 0; i < 8; i++) print_metric(&metrics[i], &first);
  print_metric(&shadow, &first);
  printf("]}\n");
  return all_pass ? 0 : 1;
}
