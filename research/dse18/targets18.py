"""Chasing 10 to 15 bps per trade with trend-following entries (shadow only).

Owner clarification: 10-15 bps is the profit to aim for, not the cost. Same
entries and gates as combo18, targets 10 and 15 bps, stop at half, equal or
twice the target, 240 bars at most: 54 variants, all fixed before the run.
A variant counts only if it makes money after cost in all four years; costs of
1 and 4 bps round trip are both reported.

Usage: same flags as combo18.py
"""
import itertools
import json

import combo18 as m

TARGETS = (10, 15)
STOPS = (0.5, 1.0, 2.0)
MAX_BARS = 240


def main():
    data = m.prepare(__doc__.splitlines()[0])
    report = []
    for entry, target, stop, gate in itertools.product(m.ENTRIES, TARGETS, STOPS, m.GATES):
        years = {key: m.summary(m.scalp(rows, entries[entry], gates[gate], target, MAX_BARS, stop * target))
                 for key, (rows, entries, gates, _) in data.items()}
        report.append({"entry": entry, "target": target, "stop": stop * target, "gate": gate, "years": years})
    print(json.dumps(report))


if __name__ == "__main__":
    main()
