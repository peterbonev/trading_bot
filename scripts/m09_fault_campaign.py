#!/usr/bin/env python3
"""Run independent M09 fault-injection modules and preserve bounded logs."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
from pathlib import Path
import subprocess
import sys

MODULES = (
    "execution_storage_fault_test",
    "recovery_scale_test",
    "durable_protection_journal_test",
    "protection_checkpoint_migration_test",
    "active_protection_generation_test",
    "protection_generation_integration_test",
    "active_generation_authority_test",
    "execution_authority_restart_test",
    "execution_reconciliation_test",
    "multifill_execution_integration_test",
    "m11_mock_lifecycle_test",
    "ctrader_demo_adapter_test",
)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--python", default=sys.executable)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    repo = args.repo.resolve()
    training = repo / "training"
    logs = (args.output.parent / "fault-logs") if args.output else None
    if logs:
        logs.mkdir(parents=True, exist_ok=True)
    rows = []
    env = dict(os.environ, PYTHONPATH=str(training), PYTHONDONTWRITEBYTECODE="1")
    for module in MODULES:
        command = [args.python, "-B", "-m", "unittest", "-v", module]
        result = subprocess.run(command, cwd=training, env=env, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                timeout=180, check=False)
        log_path = None
        if logs:
            log_path = logs / f"{module}.log"
            log_path.write_text(result.stdout, encoding="utf-8")
        rows.append(dict(module=module, exit_code=result.returncode,
                         passed=result.returncode == 0,
                         command=command, log=str(log_path) if log_path else None))
    report = {
        "schema": "TBM09FAULT01",
        "timestamp_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "status": "PASS" if all(row["passed"] for row in rows) else "FAIL",
        "physical_power_loss_qualified": False,
        "source_authenticated": False,
        "order_authorized": False,
        "production_authorized": False,
        "modules": rows,
    }
    encoded = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        temporary = args.output.with_suffix(args.output.suffix + ".tmp")
        temporary.write_text(encoded, encoding="utf-8")
        os.replace(temporary, args.output)
    print(encoded, end="")
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
