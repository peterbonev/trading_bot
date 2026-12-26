"""Contract tests for fail-closed M00 artifact verification."""
import hashlib
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import recover18
from recover18 import sha256, verify, verify_archives, verify_manifest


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

        # DSE.7 may be satisfied by file contents, never partially.
        corpus = root / "dse7"
        corpus.mkdir()
        names = [f"c{i}.npz" for i in range(10)]
        pinned = root / "pinned.sha256"
        pinned.write_text("".join(f"{hashlib.sha256(n.encode()).hexdigest()}  {n}\n" for n in names), encoding="utf-8")
        original, recover18.DSE7_CORPUS_MANIFEST = recover18.DSE7_CORPUS_MANIFEST, pinned
        try:
            status = lambda: {Path(r["path"]).name: r["status"] for r in verify(root, root)["archives"]}[recover18.DSE7_ARCHIVE]
            for n in names[:-1]:
                (corpus / n).write_bytes(n.encode())
            assert status() == "missing"
            (corpus / names[-1]).write_bytes(names[-1].encode())
            assert status() == "ok_by_content"
            (root / recover18.DSE7_ARCHIVE).write_bytes(b"wrong")
            assert status() == "mismatch"
        finally:
            recover18.DSE7_CORPUS_MANIFEST = original
    print("M00 recovery verifier PASS: manifest ok/missing/mismatch and missing archives fail closed")


if __name__ == "__main__":
    main()
