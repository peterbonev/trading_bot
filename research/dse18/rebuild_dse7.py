"""Rebuild the DSE.7 corpus from the DSE7_disaster_experts archive's generator.

Usage: python rebuild_dse7.py <unpacked dse7 dir> <output dir>

Only make() and its constants are taken from train.py, after train.py and
historical_summary.json match the pinned hashes. Byte-identical files need
standard zlib (tested with 1.3.1); zlib-ng compresses differently, so run with
LD_PRELOAD=<path to standard libz.so> on such systems. Exit 0 only if all ten
files match dse7_corpus.sha256.
"""
import argparse
import ast
import itertools
import json
import sys
import zlib
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from recover18 import DSE7_CORPUS_MANIFEST, sha256, verify_manifest

SOURCE_HASHES = {
    "train.py": "b72fc487cf5987f7d05d28ac0b2975e9e585a237e3bb88b84301505a0dd07d2a",
    "historical_summary.json": "e2e50f274677095d1eff7853de9077e141cf9adb770cd1d4fcffd18f81b8a567",
}
# name, seed, origins, generator options
SPLITS = (
    ("train", 7101, 6600, {}),
    ("calibration", 7102, 2200, {}),
    ("confirmation", 7103, 2200, {}),
    ("test", 7104, 4400, {}),
    ("shift_test", 7105, 4400, {"shift": True}),
    ("hard_train", 7106, 6600, {"hard": True}),
    ("mining_train", 7111, 6600, {"hard": True}),
    ("fresh_confirmation", 7112, 3300, {"shift": True}),
    ("fresh_test", 7113, 5500, {}),
    ("fresh_shift", 7114, 5500, {"shift": True}),
)
CONSTANTS = {"P", "NAMES", "HIST", "FUT", "SCALES", "A", "BASE", "CONSERV", "Q"}


def load_make(source):
    for name, expected in SOURCE_HASHES.items():
        if sha256(source / name) != expected:
            raise SystemExit(f"{name} does not match its pinned hash")
    body = []
    for node in ast.parse((source / "train.py").read_text()).body:
        if isinstance(node, ast.FunctionDef) and node.name == "make":
            body.append(node)
        elif isinstance(node, ast.Assign) and any(getattr(t, "id", None) in CONSTANTS for t in node.targets):
            body.append(node)
    scope = {"np": np, "itertools": itertools, "json": json, "Path": Path, "__file__": str(source / "train.py")}
    exec(compile(ast.Module(body, []), "train.py", "exec"), scope)
    return scope["make"]


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    make = load_make(args.source.resolve())
    args.output.mkdir(parents=True, exist_ok=True)
    for name, seed, origins, options in SPLITS:
        np.savez_compressed(args.output / f"{name}.npz", **make(seed, origins, **options))
        print("built", name, flush=True)
    report = verify_manifest(args.output, DSE7_CORPUS_MANIFEST)
    print(f"verified {report['counts']['ok']}/{report['total']} (zlib {zlib.ZLIB_RUNTIME_VERSION}, numpy {np.__version__})")
    return 0 if report["counts"]["ok"] == report["total"] == len(SPLITS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
