"""Native/Python parity for M02.6 causal pivot discovery and confirmation."""
from __future__ import annotations

import math
import subprocess
import sys
import unittest
from pathlib import Path

try:
    from .causal_pivot_reference import CausalPivotReference
except ImportError:  # Direct script invocation used by CTest.
    from causal_pivot_reference import CausalPivotReference


def push_line(asof, t, o, h, l, c):
    return (f"P {asof} {t} {repr(float(o))} {repr(float(h))} "
            f"{repr(float(l))} {repr(float(c))}")


def build_commands():
    commands = ["I 1"]
    high = [102, 102, 102, 102, 103]
    low = [99, 98, 90, 98, 98]
    for i in range(5):
        mid = (high[i] + low[i]) / 2.0
        commands.append(push_line(i + 1, i + 1, mid, high[i], low[i], mid))
    for t, h, l in ((6, 120, 101), (7, 105, 102), (8, 104, 102),
                    (9, 125, 103), (10, 106, 103), (11, 105, 103),
                    (12, 110, 103), (13, 107, 103), (14, 106, 103)):
        mid = (h + l) / 2.0
        commands.append(push_line(t, t, mid, h, l, mid))
    commands.extend(["C 14 1", "C 14 2", "S 14 1", "S 14 2", "C 13 2"])
    commands.extend([
        push_line(14, 14, 103, 104, 102, 103),
        push_line(14, 15, 104.5, 105, 104, 105),
        push_line(15, 15, 105, 104, 106, 105),
        push_line(15, 15, float("nan"), 105, 101, 104),
        push_line(20, 20, 103, 104, 102, 103),
        "C 20 32",
    ])

    for i in range(200):
        phase, cycle = i % 8, i // 8
        high, low = 103.0, 97.0
        if phase == 3:
            high, low = 120.0 + cycle, 98.0
        elif phase == 7:
            high, low = 102.0, 80.0 - cycle
        mid = (high + low) / 2.0
        commands.append(push_line(i + 1, i + 1, mid, high, low, mid))
    commands.extend(["C 200 31", "C 200 32", "S 200 32"])
    commands.append("I 1")
    for i in range(5):
        high, low = (130.0, 70.0) if i == 2 else (105.0, 95.0)
        mid = (high + low) / 2.0
        commands.append(push_line(i + 1, i + 1, mid, high, low, mid))
    return commands


def expected_lines(commands):
    state = None
    out = []
    for command in commands:
        parts = command.split()
        kind = parts[0]
        if kind == "I":
            state = CausalPivotReference(int(parts[1])) if int(parts[1]) > 0 else None
            out.append(f"I {1 if state else 0}")
        elif kind == "P":
            asof, t = int(parts[1]), int(parts[2])
            o, h, l, c = map(float, parts[3:7])
            u = state.push(asof, t, o, h, l, c)
            p, q = u["pivot"], u["previous"]
            out.append(
                f"P {int(u['ok'])} {u['flags']} {p[0]!r} {p[1]} {p[2]} {p[3]} "
                f"{q[0]!r} {q[1]} {q[2]} {q[3]} {u['previous_valid_from']} "
                f"{u['previous_valid_until']} {u['series_valid_from']} "
                f"{u['series_valid_until']} {u['event_at']} {u['pivot_count']} "
                f"{u['series_id']}"
            )
        else:
            asof, cap = int(parts[1]), int(parts[2])
            ok, required, values = state.copy(asof, cap)
            out.append(f"{kind} {int(ok)} {required}")
            if ok:
                for price, at, confirmed, polarity in values:
                    if kind == "C":
                        out.append(f"V {price!r} {at} {confirmed} {polarity}")
                    else:
                        out.append(f"W {price!r} {at}")
    return out


def token_equal(want, got):
    try:
        return math.isclose(float(want), float(got), rel_tol=1e-12, abs_tol=1e-12)
    except ValueError:
        return want == got


class CausalPivotParityTest(unittest.TestCase):
    executable: Path

    @classmethod
    def setUpClass(cls):
        cls.commands = build_commands()
        cls.expected = expected_lines(cls.commands)
        cls.actual = cls.run_native("\n".join(cls.commands) + "\n")

    @classmethod
    def run_native(cls, text):
        result = subprocess.run([str(cls.executable)], input=text, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
        if result.returncode or result.stderr:
            raise RuntimeError(f"native dump failed: {result.returncode}: {result.stderr}")
        return result.stdout.splitlines()

    def test_complete_native_reference_parity(self):
        self.assertEqual(self.run_native("\n".join(self.commands) + "\n"), self.actual)
        self.assertEqual(len(self.actual), len(self.expected))
        for index, (want, got) in enumerate(zip(self.expected, self.actual)):
            want_tokens, got_tokens = want.split(), got.split()
            self.assertEqual(len(want_tokens), len(got_tokens), (index, want, got))
            for column, (a, b) in enumerate(zip(want_tokens, got_tokens)):
                self.assertTrue(token_equal(a, b), (index, column, want, got))

    def test_causal_confirmation_and_gap_identity(self):
        ref = CausalPivotReference(1)
        high = [102, 102, 102, 102, 103]
        low = [99, 98, 90, 98, 98]
        for i in range(4):
            update = ref.push(i + 1, i + 1, (high[i] + low[i]) / 2,
                              high[i], low[i], (high[i] + low[i]) / 2)
            self.assertEqual(update["flags"], 0)
            self.assertEqual(ref.pivot_count, 0)
        update = ref.push(5, 5, (high[4] + low[4]) / 2, high[4], low[4],
                          (high[4] + low[4]) / 2)
        self.assertEqual(update["pivot"], (90.0, 3, 5, -1))
        self.assertEqual(update["flags"], 3)
        gap = ref.push(20, 20, 103, 104, 102, 103)
        self.assertEqual(gap["flags"], 8)
        self.assertEqual((gap["series_valid_from"], gap["series_valid_until"]), (5, 20))
        self.assertEqual(ref.pivot_count, 0)
        self.assertEqual(ref.series_id, 2)

    def test_replacement_validity_and_bounded_copy(self):
        ref = CausalPivotReference(1)
        high = [102, 102, 102, 102, 103, 120, 105, 104, 125, 106, 105, 110, 107, 106]
        low = [99, 98, 90, 98, 98, 101, 102, 102, 103, 103, 103, 103, 103, 103]
        for index, (h, l) in enumerate(zip(high, low)):
            update = ref.push(index + 1, index + 1, (h + l) / 2, h, l, (h + l) / 2)
        self.assertEqual(update["flags"], 32)
        ok, required, values = ref.copy(14, 1)
        self.assertFalse(ok)
        self.assertEqual(required, 2)
        ok, required, values = ref.copy(14, 2)
        self.assertTrue(ok)
        self.assertEqual(required, 2)
        self.assertEqual([item[0] for item in values], [90.0, 125.0])
        self.assertEqual(ref.replacements, 1)


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        raise SystemExit(f"usage: {argv[0]} CAUSAL_PIVOT_DUMP")
    CausalPivotParityTest.executable = Path(argv[1]).resolve()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(CausalPivotParityTest)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

