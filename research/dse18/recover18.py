#!/usr/bin/env python3
"""Verify recovered DSE.17/DSE.18 predecessor artifacts by SHA-256.

This recovery checks identities only. It never downloads data, invents weights,
or promotes a model. A non-zero exit means the DSE.18 training gate stays HOLD.
"""
import argparse
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
DSE17 = ROOT / "research" / "dse17"
PREDECESSORS = {
    "DSE16_symmetric_experts_trained.zip": "6f0a62aeea6cc3e3f255db629f7ad430807d52b1aaa3adfb31d0c89d91bd2898",
    "DSE7_training_corpus.zip": "11a00317b8d7979e1de596185bff8f029d86be233370a311bee03722c893e6f9",
    "DSE8_symmetric_experts.zip": "b10dcc4dffd0a46bc0570f392bcd1711a01b28126c4d629bd8808a5b9eb57c6d",
}


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_dse17(directory):
    rows = [line.split() for line in (directory / "SHA256SUMS").read_text().splitlines()]
    missing, mismatched, verified = [], [], []
    for expected, relative in rows:
        path = directory / relative
        if not path.is_file():
            missing.append(relative)
        else:
            actual = digest(path)
            (verified if actual == expected else mismatched).append(relative)
    return {
        "manifest_entries": len(rows),
        "verified": len(verified),
        "missing": missing,
        "mismatched": mismatched,
    }


def verify_predecessors(directory):
    found = {}
    if directory is not None:
        for name, expected in PREDECESSORS.items():
            path = directory / name
            if path.is_file():
                actual = digest(path)
                found[name] = {"path": str(path), "sha256": actual, "verified": actual == expected}
            else:
                found[name] = {"path": str(path), "sha256": None, "verified": False}
    else:
        for name in PREDECESSORS:
            found[name] = {"path": None, "sha256": None, "verified": False}
    return found


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dse17", type=Path, default=DSE17)
    parser.add_argument("--artifacts", type=Path, help="directory holding the three predecessor archives")
    args = parser.parse_args()
    manifest = verify_dse17(args.dse17)
    archives = verify_predecessors(args.artifacts)
    blockers = []
    if manifest["missing"]:
        blockers.append(f"DSE.17 manifest missing {len(manifest['missing'])} files")
    if manifest["mismatched"]:
        blockers.append(f"DSE.17 manifest hash mismatch {len(manifest['mismatched'])} files")
    for name, result in archives.items():
        if not result["verified"]:
            blockers.append(f"predecessor archive missing or unverified: {name}")
    report = {
        "status": "PASS" if not blockers else "BLOCKED",
        "dse17": manifest,
        "predecessors": archives,
        "blockers": blockers,
        "authority": "research-only; no weight activation or order authority",
    }
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if not blockers else 2


if __name__ == "__main__":
    raise SystemExit(main())
