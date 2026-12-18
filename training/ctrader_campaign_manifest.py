#!/usr/bin/env python3
"""Build immutable cTrader diagnostic campaign manifests from local captures."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import tempfile

from ctrader_capture_review import verify
from ctrader_historical_sides import HOUR, need, pin, pos

QUOTE_ROW = struct.Struct("<QQdd")


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def file_sha(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _local_path(base, value, kind="path"):
    need(type(value) is str and value, f"{kind} path")
    relative = Path(value)
    need(not relative.is_absolute() and ".." not in relative.parts, f"{kind} relative path")
    target = base / relative
    resolved = target.resolve()
    need(resolved.is_relative_to(base.resolve()) and target.is_dir() and not target.is_symlink(),
         f"{kind} directory")
    return relative, resolved


def verify_capture(capture_dir, account):
    review = verify(capture_dir, account)
    need(review.get("status") == "REPRODUCIBLE_SIDE_DIAGNOSTIC", "capture review status")
    scope_path = Path(capture_dir) / "scope.json"
    raw = scope_path.read_bytes()
    need(sha(raw) == review["artifacts"].get("scope.json"), "capture scope pin")
    scope = json.loads(raw)
    identity = scope["identity"]
    need(identity.get("environment") == "demo", "demo capture required")
    need(pin(identity) == review["identity_sha256"], "capture identity pin")
    report = review["report"]
    need(report.get("status") == "SIDE_DIAGNOSTIC_PASS_BBO_HOLD" and
         report.get("paired_h1", 0) >= 101 and not report.get("missing_h1"),
         "side diagnostic coverage")
    need(pos(scope.get("start")) and pos(scope.get("end")) and
         scope["start"] % HOUR == scope["end"] % HOUR == 0 and
         scope["start"] < scope["end"], "capture bounds")
    return {
        "review": review,
        "scope": scope,
        "identity": identity,
        "review_sha256": pin(review),
        "raw_manifest_sha256": pin(review["artifacts"]),
        "identity_sha256": review["identity_sha256"],
        "start_ms": scope["start"],
        "end_ms": scope["end"],
        "paired_h1": report["paired_h1"],
        "missing_h1": report["missing_h1"],
        "counts": report["counts"],
    }


def verify_stream(stream_dir, capture):
    stream_dir = Path(stream_dir)
    need(stream_dir.is_dir() and not stream_dir.is_symlink(), "normalized stream directory")
    names = {item.name for item in stream_dir.iterdir()}
    need(names == {"report.json", "quotes.tbq", "quotes.evidence.jsonl"},
         "normalized stream artifact set")
    for name in names:
        path = stream_dir / name
        need(path.is_file() and not path.is_symlink(), "normalized stream artifact")
        need(path.stat().st_size <= 256 * 1024 * 1024, "normalized stream artifact size")
    raw_report = (stream_dir / "report.json").read_bytes()
    report = json.loads(raw_report)
    need(report.get("schema") == "TBCTRADERSTATESTREAM01" and
         report.get("status") == "RECONSTRUCTED_STREAM_DIAGNOSTIC_ONLY",
         "normalized stream schema/status")
    need(report.get("review_sha256") == capture["review_sha256"] and
         report.get("identity_sha256") == capture["identity_sha256"] and
         report.get("calendar_sha256") == pin(capture["scope"]["calendar"]),
         "normalized stream provenance binding")
    for flag in ("source_authenticated", "execution_qualified",
                 "training_qualified", "production_qualified"):
        need(report.get(flag) is False, f"stream non-qualification flag {flag}")
    quotes_path = stream_dir / "quotes.tbq"
    sidecar_path = stream_dir / "quotes.evidence.jsonl"
    quotes_sha = file_sha(quotes_path)
    sidecar_sha = file_sha(sidecar_path)
    need(report.get("stream_sha256") == quotes_sha and
         report.get("sidecar_sha256") == sidecar_sha, "normalized stream hashes")
    raw_quotes = quotes_path.read_bytes()
    need(len(raw_quotes) >= 8 + QUOTE_ROW.size and raw_quotes[:8] == b"TBQSEQ01" and
         (len(raw_quotes) - 8) % QUOTE_ROW.size == 0, "TBQSEQ01 layout")
    quote_rows = (len(raw_quotes) - 8) // QUOTE_ROW.size
    lines = sidecar_path.read_text(encoding="utf-8").splitlines()
    need(len(lines) == quote_rows, "sidecar row count")
    diagnostic = report.get("diagnostic")
    need(isinstance(diagnostic, dict) and
         diagnostic.get("paired_h1") == capture["paired_h1"] and
         diagnostic.get("execution_qualified") is False and
         diagnostic.get("training_qualified") is False, "stream diagnostic")
    return {
        "report_sha256": sha(raw_report),
        "stream_sha256": quotes_sha,
        "sidecar_sha256": sidecar_sha,
        "quotes": quote_rows,
        "freshness_ms": report["freshness_ms"],
        "gap_ms": report["gap_ms"],
        "paired_h1": diagnostic["paired_h1"],
    }


def _stream_key(identity):
    return "|".join((
        str(identity["broker"]), identity["environment"],
        str(identity["account_alias"]), str(identity["symbol"]),
        str(identity["symbol_id"]), str(identity["digits"]),
    ))


def build(plan_path):
    plan_path = Path(plan_path).resolve()
    need(plan_path.is_file() and not plan_path.is_symlink(), "campaign plan")
    raw_plan = plan_path.read_bytes()
    plan = json.loads(raw_plan)
    need(set(plan) == {"schema", "entries"} and
         plan.get("schema") == "TBCTRADERCAMPAIGNPLAN01", "campaign plan schema")
    entries = plan.get("entries")
    need(isinstance(entries, list) and 0 < len(entries) <= 64, "campaign entries")
    base = plan_path.parent
    output_entries = []
    groups = {}
    seen_paths = set()

    for index, raw_entry in enumerate(entries):
        need(isinstance(raw_entry, dict) and
             set(raw_entry) <= {"capture", "stream", "account"} and
             {"capture", "account"} <= set(raw_entry), "campaign entry fields")
        account = raw_entry.get("account")
        need(type(account) is int and not isinstance(account, bool) and pos(account),
             "campaign local account")
        capture_rel, capture_dir = _local_path(base, raw_entry["capture"], "capture")
        need(capture_rel not in seen_paths, "duplicate capture path")
        seen_paths.add(capture_rel)
        capture = verify_capture(capture_dir, account)
        stream = None
        stream_rel = None
        if "stream" in raw_entry:
            stream_rel, stream_dir = _local_path(base, raw_entry["stream"], "stream")
            stream = verify_stream(stream_dir, capture)
        identity = capture["identity"]
        key = _stream_key(identity)
        window = (capture["start_ms"], capture["end_ms"])
        record = {
            "entry_index": index,
            "stream_key": key,
            "broker": identity["broker"],
            "environment": identity["environment"],
            "account_alias": identity["account_alias"],
            "symbol": identity["symbol"],
            "symbol_id": identity["symbol_id"],
            "digits": identity["digits"],
            "identity_sha256": capture["identity_sha256"],
            "capture_path": str(capture_rel).replace(os.sep, "/"),
            "stream_path": None if stream_rel is None else str(stream_rel).replace(os.sep, "/"),
            "start_ms": window[0],
            "end_ms": window[1],
            "paired_h1": capture["paired_h1"],
            "raw_manifest_sha256": capture["raw_manifest_sha256"],
            "review_sha256": capture["review_sha256"],
            "raw_artifacts": capture["review"]["artifacts"],
            "normalized_stream": stream,
            "duplicate_of": None,
        }
        group = groups.setdefault(key, {"identity": identity, "windows": []})
        duplicate_of = None
        for prior in output_entries:
            if prior["stream_key"] != key or prior["duplicate_of"] is not None:
                continue
            same_window = (prior["start_ms"], prior["end_ms"]) == window
            overlap = prior["start_ms"] < record["end_ms"] and \
                record["start_ms"] < prior["end_ms"]
            if same_window:
                identical = (prior["raw_manifest_sha256"] == record["raw_manifest_sha256"] and
                             prior["review_sha256"] == record["review_sha256"] and
                             prior["normalized_stream"] == record["normalized_stream"])
                need(identical, "overlapping conflicting cTrader stream window")
                duplicate_of = prior["entry_index"]
                break
            if overlap:
                raise ValueError("overlapping conflicting cTrader stream window")
        record["duplicate_of"] = duplicate_of
        if duplicate_of is None:
            group["windows"].append(index)
        output_entries.append(record)

    streams = []
    for key in sorted(groups):
        group = groups[key]
        identity = group["identity"]
        windows = []
        for entry_index in group["windows"]:
            item = output_entries[entry_index]
            windows.append({
                "entry_index": entry_index,
                "start_ms": item["start_ms"],
                "end_ms": item["end_ms"],
                "paired_h1": item["paired_h1"],
                "review_sha256": item["review_sha256"],
                "raw_manifest_sha256": item["raw_manifest_sha256"],
                "normalized_stream": item["normalized_stream"],
            })
        streams.append({
            "stream_key": key,
            "broker": identity["broker"],
            "environment": identity["environment"],
            "account_alias": identity["account_alias"],
            "symbol": identity["symbol"],
            "symbol_id": identity["symbol_id"],
            "digits": identity["digits"],
            "identity_sha256": pin(identity),
            "windows": windows,
            "execution_qualified": False,
            "training_qualified": False,
            "production_qualified": False,
        })

    unique = [item for item in output_entries if item["duplicate_of"] is None]
    body = {
        "schema": "TBCTRADERCAMPAIGNCERT01",
        "status": "CTRADER_CAMPAIGN_COMPONENT_PASS_DIAGNOSTIC_ONLY",
        "plan_sha256": sha(raw_plan),
        "entries": output_entries,
        "streams": streams,
        "totals": {
            "captures": len(output_entries),
            "unique_captures": len(unique),
            "duplicates": len(output_entries) - len(unique),
            "streams": len(streams),
            "windows": len(unique),
            "normalized_streams": sum(item["normalized_stream"] is not None for item in unique),
            "raw_artifacts": sum(len(item["raw_artifacts"]) for item in unique),
            "paired_h1": sum(item["paired_h1"] for item in unique),
        },
        "source_authenticated": False,
        "execution_qualified": False,
        "training_qualified": False,
        "production_qualified": False,
        "bbo_hold": True,
        "reason": "independent BID/ASK side captures are diagnostic; no executable simultaneous BBO or broker authority",
    }
    body["campaign_sha256"] = pin(body)
    return body


def write_immutable(path, encoded):
    path = Path(path)
    if path.exists():
        need(path.read_bytes() == encoded, "refusing to overwrite immutable campaign manifest")
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "wb") as handle:
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
        directory = os.open(str(path.parent), os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        Path(temporary).unlink(missing_ok=True)
    return True


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    manifest = build(args.plan)
    encoded = (json.dumps(manifest, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()
    write_immutable(args.output, encoded)
    print(encoded.decode(), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
