"""Native/Python parity for M02.7 strategy identity, validity and deduplication."""
from __future__ import annotations

import math
import subprocess
import sys
import unittest
from pathlib import Path

try:
    from .strategy_ontology_reference import (
        active, deduplicate, equivalent, identity, intersects, validate,
    )
except ImportError:  # Direct script invocation used by CTest.
    from strategy_ontology_reference import (
        active, deduplicate, equivalent, identity, intersects, validate,
    )


def descriptor(**overrides):
    value = {
        "broker_id": 11, "instrument_id": 22, "family": 1,
        "variant_mask": 1, "timeframe_minutes": 15, "polarity": 1,
        "parameter_count": 1, "parameter": [.618] + [0.0] * 7,
        "valid_from": 200, "valid_until": 2000, "evidence_id": 100,
    }
    value.update(overrides)
    value["parameter"] = list(value["parameter"])
    return value


def encode_descriptor(value):
    return " ".join([
        str(value["broker_id"]), str(value["instrument_id"]),
        str(value["family"]), str(value["variant_mask"]),
        str(value["timeframe_minutes"]), str(value["polarity"]),
        str(value["parameter_count"]),
        *(repr(float(item)) for item in value["parameter"]),
        str(value["valid_from"]), str(value["valid_until"]),
        str(value["evidence_id"]),
    ])


def output_descriptor(value):
    ident = identity(value)
    if ident is None:
        id0 = id1 = "0000000000000000"
    else:
        id0, id1 = (f"{ident[0]:016x}", f"{ident[1]:016x}")
    return " ".join([
        "O", str(value["broker_id"]), str(value["instrument_id"]),
        str(value["family"]), str(value["variant_mask"]),
        str(value["timeframe_minutes"]), str(value["polarity"]),
        str(value["parameter_count"]), str(value["valid_from"]),
        str(value["valid_until"]), str(value["evidence_id"]),
        *(repr(float(item)) for item in value["parameter"]),
        id0, id1,
    ])


def build_case():
    fib = descriptor()
    fib_dup = descriptor(valid_from=300, valid_until=1800, evidence_id=101)
    fib_other_broker = descriptor(broker_id=12)
    fib_other_instrument = descriptor(instrument_id=23, evidence_id=106)
    harmonic = descriptor(
        family=2, variant_mask=1, polarity=1, parameter_count=4,
        parameter=[.618, .5, 1.272, .786] + [0.0] * 4,
        valid_from=1040, valid_until=2000, evidence_id=102)
    harmonic_perturbed = descriptor(
        family=2, variant_mask=1, polarity=1, parameter_count=4,
        parameter=[.619, .5, 1.272, .786] + [0.0] * 4,
        valid_from=1100, valid_until=1800, evidence_id=103)
    harmonic_other_tf = descriptor(
        family=2, variant_mask=1, polarity=1, parameter_count=4,
        parameter=[.618, .5, 1.272, .786] + [0.0] * 4,
        timeframe_minutes=30, valid_from=1040, valid_until=2000, evidence_id=104)
    elliott = descriptor(
        family=3, variant_mask=1, polarity=1, parameter_count=4,
        parameter=[.2, 1.6, .2, 1.2] + [0.0] * 4,
        timeframe_minutes=60, valid_from=1055, valid_until=2000, evidence_id=105)
    disjoint = descriptor(valid_from=2000, valid_until=3000, evidence_id=107)

    commands, expected = [], []
    for value in (fib, fib_dup, fib_other_broker, harmonic, elliott):
        commands.extend(["V", encode_descriptor(value)])
        expected.append(f"V {int(validate(value))}")
    invalid = descriptor(broker_id=0)
    commands.extend(["V", encode_descriptor(invalid)])
    expected.append("V 0")
    invalid = descriptor(parameter=[.618, .1] + [0.0] * 6)
    commands.extend(["V", encode_descriptor(invalid)])
    expected.append("V 0")
    invalid = descriptor(family=2, variant_mask=1, polarity=0, parameter_count=4,
                         parameter=[.618, .5, 1.272, .786] + [0.0] * 4)
    commands.extend(["V", encode_descriptor(invalid)])
    expected.append("V 0")
    invalid = descriptor(parameter=[float("nan")] + [0.0] * 7)
    commands.extend(["V", encode_descriptor(invalid)])
    expected.append("V 0")

    for value in (fib, fib_dup, fib_other_broker, invalid):
        commands.extend(["I", encode_descriptor(value)])
        ident = identity(value)
        if ident is None:
            expected.append("I 0 0000000000000000 0000000000000000")
        else:
            expected.append(f"I 1 {ident[0]:016x} {ident[1]:016x}")

    for value, asof in ((fib, 200), (fib, 199), (fib, 2000)):
        commands.extend(["A", encode_descriptor(value) + f" {asof}"])
        expected.append(f"A {int(active(value, asof))}")

    pair_cases = [
        (fib, fib_dup, 0.0), (harmonic, harmonic_perturbed, 0.0),
        (harmonic, harmonic_perturbed, .01), (fib, fib_other_broker, .25),
        (harmonic, harmonic_other_tf, .25),
    ]
    for a, b, tolerance in pair_cases:
        commands.extend([f"E {tolerance!r}", encode_descriptor(a), encode_descriptor(b)])
        expected.append(f"E {int(equivalent(a, b, tolerance))}")
    commands.extend(["E -0.01", encode_descriptor(fib), encode_descriptor(fib)])
    expected.append("E 0")

    for a, b in ((fib, fib_dup), (fib, disjoint)):
        commands.extend(["N", encode_descriptor(a), encode_descriptor(b)])
        expected.append(f"N {int(intersects(a, b))}")

    sequence = [fib, fib_dup, harmonic, harmonic_perturbed, harmonic_other_tf,
                elliott, fib_other_instrument]
    for asof, tolerance, cap, values in (
        (1150, .01, 4, sequence),
        (1150, .01, 7, sequence),
        (2500, .01, 7, sequence),
    ):
        commands.append(f"Q {asof} {tolerance!r} {cap} {len(values)}")
        commands.extend(encode_descriptor(value) for value in values)
        ok, required, output = deduplicate(values, asof, tolerance, cap)
        expected.append(f"Q {int(ok)} {required}")
        if ok:
            expected.extend(output_descriptor(value) for value in output)

    invalid_sequence = list(sequence)
    invalid_sequence[-1] = invalid
    commands.append(f"Q 1150 0.01 7 {len(invalid_sequence)}")
    commands.extend(encode_descriptor(value) for value in invalid_sequence)
    expected.append("Q 0 0")

    chain = [descriptor(parameter=[value] + [0.0] * 7)
             for value in (.500, .505, .511)]
    commands.append("Q 1150 0.01 3 3")
    commands.extend(encode_descriptor(value) for value in chain)
    ok, required, output = deduplicate(chain, 1150, .01, 3)
    expected.append(f"Q {int(ok)} {required}")
    if ok:
        expected.extend(output_descriptor(value) for value in output)
    return commands, expected


def tokens_equal(want, got):
    try:
        return math.isclose(float(want), float(got), rel_tol=1e-12, abs_tol=1e-12)
    except ValueError:
        return want == got


class StrategyOntologyParityTest(unittest.TestCase):
    executable: Path

    @classmethod
    def setUpClass(cls):
        cls.commands, cls.expected = build_case()
        cls.text = "\n".join(cls.commands) + "\n"
        cls.actual = cls.run_native(cls.text)

    @classmethod
    def run_native(cls, text):
        result = subprocess.run([str(cls.executable)], input=text, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
        if result.returncode or result.stderr:
            raise RuntimeError(f"native dump failed: {result.returncode}: {result.stderr}")
        return result.stdout.splitlines()

    def test_complete_native_reference_parity(self):
        self.assertEqual(self.run_native(self.text), self.actual)
        self.assertEqual(len(self.actual), len(self.expected))
        for index, (want, got) in enumerate(zip(self.expected, self.actual)):
            want_tokens, got_tokens = want.split(), got.split()
            self.assertEqual(len(want_tokens), len(got_tokens), (index, want, got))
            for column, (a, b) in enumerate(zip(want_tokens, got_tokens)):
                if want_tokens[0] in ("I", "O") and column >= len(want_tokens) - 2:
                    self.assertEqual(a, b, (index, column, want, got))
                else:
                    self.assertTrue(tokens_equal(a, b), (index, column, want, got))

    def test_identity_and_deduplication_identities(self):
        fib = descriptor()
        duplicate = descriptor(valid_from=300, valid_until=1800, evidence_id=999)
        self.assertEqual(identity(fib), identity(duplicate))
        self.assertTrue(equivalent(fib, duplicate, 0.0))
        self.assertTrue(intersects(fib, duplicate))
        changed = descriptor(broker_id=12)
        self.assertNotEqual(identity(fib), identity(changed))
        self.assertFalse(equivalent(fib, changed, .25))
        sequence = [fib, duplicate, changed]
        ok, required, output = deduplicate(sequence, 500, .01, 3)
        self.assertTrue(ok)
        self.assertEqual(required, 2)
        self.assertEqual([item["evidence_id"] for item in output], [100, 100])

    def test_zero_parameter_canonical_identity(self):
        a = descriptor(family=4, variant_mask=0, polarity=0,
                       parameter_count=1, parameter=[0.0] + [0.0] * 7)
        b = dict(a)
        b["parameter"] = [-0.0] + [0.0] * 7
        self.assertEqual(identity(a), identity(b))


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        raise SystemExit(f"usage: {argv[0]} STRATEGY_ONTOLOGY_DUMP")
    StrategyOntologyParityTest.executable = Path(argv[1]).resolve()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(StrategyOntologyParityTest)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
