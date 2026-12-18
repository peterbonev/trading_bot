#!/usr/bin/env python3
"""Release-oriented M09 security checks; never accesses credentials or brokers."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

PATTERNS = {
    "private_key": re.compile("-----BEGIN [A-Z0-9 ]*" + "PRIVATE KEY-----"),
    "github_token": re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"),
    "aws_key": re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
}
BROKER_SYMBOL = re.compile(r"(broker|place_order|send_order|submit_order|jforex|ctrader|quickfix)", re.I)


def tracked_secret_scan(repo: Path):
    names = subprocess.check_output(["git", "-C", str(repo), "ls-files", "-z"]).decode().split("\0")
    findings = []
    checked = 0
    for name in names:
        if not name:
            continue
        path = repo / name
        if name.startswith(("tests/", "docs/", "experiments/", "research/")) or name == "scripts/m09_security_check.py":
            continue
        if not path.is_file() or path.stat().st_size > 1_000_000:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeError, OSError):
            continue
        checked += 1
        for kind, pattern in PATTERNS.items():
            if pattern.search(text):
                findings.append({"path": name, "kind": kind})
    return {"name": "tracked_secret_scan", "passed": not findings,
            "checked_files": checked, "findings": findings}


def run(command, cwd):
    p = subprocess.run(command, cwd=cwd, text=True, stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, timeout=30)
    return p


def binary_symbol_check(path: Path, cwd: Path):
    p = run(["nm", "-u", str(path)], cwd)
    if p.returncode:
        return {"name": f"symbols:{path.name}", "passed": False, "error": p.stderr.strip()}
    hits = sorted({line.strip() for line in p.stdout.splitlines() if BROKER_SYMBOL.search(line)})
    return {"name": f"symbols:{path.name}", "passed": not hits, "hits": hits}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--stable", type=Path, required=True)
    parser.add_argument("--shadow", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    repo = args.repo.resolve()
    stable = args.stable.resolve()
    shadow = args.shadow.resolve()
    checks = [tracked_secret_scan(repo)]
    status = run([str(stable), "--status"], repo)
    checks.append({"name": "stable_status", "passed": status.returncode == 0 and
                   "PRODUCTION_HOLD" in status.stdout and "orders_authorized=false" in status.stdout})
    live = run([str(stable), "--live"], repo)
    checks.append({"name": "stable_live_refused", "passed": live.returncode != 0})
    shadow_status = run([str(shadow), "--status"], repo)
    checks.append({"name": "shadow_status", "passed": shadow_status.returncode == 0 and
                   "SHADOW_ONLY" in shadow_status.stdout and "broker_access=false" in shadow_status.stdout})
    shadow_live = run([str(shadow), "--live"], repo)
    checks.append({"name": "shadow_live_refused", "passed": shadow_live.returncode != 0})
    checks.append(binary_symbol_check(stable, repo))
    checks.append(binary_symbol_check(shadow, repo))
    report = {
        "schema": "TBM09SECURITY01",
        "status": "COMPONENT_PASS" if all(c["passed"] for c in checks) else "FAIL",
        "external_credential_and_host_audit": "NOT_EXECUTED",
        "physical_hardware_policy_qualified": False,
        "production_authorized": False,
        "checks": checks,
    }
    encoded = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(encoded, encoding="utf-8")
    print(encoded, end="")
    return 0 if report["status"] == "COMPONENT_PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
