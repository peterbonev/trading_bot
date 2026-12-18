"""M00 hash verification for DSE.16/DSE.7/DSE.8 archives and DSE.17 files.

This tool never extracts or executes an archive. Missing or mismatched entries
return a nonzero status so incomplete predecessor recovery cannot look green.
"""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REQUIRED_ARCHIVES = {
    "DSE16_symmetric_experts_trained.zip": "6f0a62aeea6cc3e3f255db629f7ad430807d52b1aaa3adfb31d0c89d91bd2898",
    "DSE7_training_corpus.zip": "11a00317b8d7979e1de596185bff8f029d86be233370a311bee03722c893e6f9",
    "DSE8_symmetric_experts.zip": "b10dcc4dffd0a46bc0570f392bcd1711a01b28126c4d629bd8808a5b9eb57c6d",
}


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_manifest(base, manifest="SHA256SUMS"):
    base = Path(base)
    rows = []
    for line in (base / manifest).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        expected, name = line.split(None, 1)
        name = name.lstrip("*")
        path = base / name
        if not path.is_file():
            status = "missing"
        elif sha256(path) != expected:
            status = "mismatch"
        else:
            status = "ok"
        rows.append({"path": name, "expected": expected, "status": status})
    counts = {status: sum(row["status"] == status for row in rows) for status in ("ok", "missing", "mismatch")}
    return {"manifest": str(base / manifest), "total": len(rows), "counts": counts, "files": rows}


def verify_archives(directory):
    directory = Path(directory)
    rows = []
    for name, expected in REQUIRED_ARCHIVES.items():
        path = directory / name
        if not path.is_file():
            status = "missing"
        elif sha256(path) != expected:
            status = "mismatch"
        else:
            status = "ok"
        rows.append({"path": str(path), "expected": expected, "status": status})
    return rows


def verify(artifact_dir, dse17_dir=None):
    dse17_dir = Path(dse17_dir) if dse17_dir else ROOT / "research" / "dse17"
    archives = verify_archives(artifact_dir)
    manifest = verify_manifest(dse17_dir)
    complete = all(row["status"] == "ok" for row in archives) and manifest["counts"]["ok"] == manifest["total"]
    return {"complete": complete, "archives": archives, "dse17_manifest": manifest}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--artifact-dir", type=Path, default=ROOT / "recovered")
    parser.add_argument("--dse17-dir", type=Path, default=ROOT / "research" / "dse17")
    args = parser.parse_args()
    report = verify(args.artifact_dir, args.dse17_dir)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
