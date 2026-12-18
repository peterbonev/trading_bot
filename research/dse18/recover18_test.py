"""Contract tests for fail-closed M00 artifact verification."""
import hashlib
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from recover18 import sha256, verify_archives, verify_manifest


def main():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        (root / "a.bin").write_bytes(b"alpha")
        (root / "b.bin").write_bytes(b"beta")
        ha, hb = hashlib.sha256(b"alpha").hexdigest(), hashlib.sha256(b"beta").hexdigest()
        (root / "SHA256SUMS").write_text(f"{ha}  ./a.bin\n{hb}  ./b.bin\n{ha}  ./missing.bin\n", encoding="utf-8")
        manifest = verify_manifest(root)
        assert manifest["total"] == 3 and manifest["counts"] == {"ok": 2, "missing": 1, "mismatch": 0}
        (root / "b.bin").write_bytes(b"changed")
        manifest = verify_manifest(root)
        assert manifest["counts"] == {"ok": 1, "missing": 1, "mismatch": 1}
        rows = verify_archives(root)
        assert len(rows) == 3 and all(row["status"] == "missing" for row in rows)
        assert sha256(root / "a.bin") == ha
    print("M00 recovery verifier PASS: manifest ok/missing/mismatch and missing archives fail closed")


if __name__ == "__main__":
    main()
