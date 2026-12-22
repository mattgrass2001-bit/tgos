"""Run the build gate's own Python (image/build/build.sh section 8b, the heredoc between <<'PY' and PY) on made-up image
roots, through bash with the same `set -xeuo pipefail ... | tee` pipeline, and report whether bash stops.

  python3 -I evidence/fixes/boot-files/review/gate_run.py REPO_ROOT

Only three strings of the heredoc are replaced, by text: /usr/lib/tgos/src (the repository's src), the list's path
(a temporary list) and Path("/") (a temporary image root). Test-only: the kernel is the Fedora 45 MokManager PE from
tests/fixtures (any PE image will do).
"""
import gzip
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path


def main(repo: str) -> int:
    repo = Path(repo).resolve()
    sys.path.insert(0, str(repo / "src"))
    from tgos.policy.authenticode import authenticode_digest
    build = (repo / "image/build/build.sh").read_text()
    gate = build[build.index("# --- 8b. "):build.index("# --- 9. ")]
    start = gate.index("\n", gate.index("<<'PY'")) + 1
    code = gate[start:gate.rindex("\nPY\n")]
    pe = gzip.decompress((repo / "tests/fixtures/shim/fedora-45-shim-x64-16.1-7.mmx64.efi.gz").read_bytes())
    rows = []
    for case in ("listed", "initrd changed", "unknown variant", "list unreadable", "bad entry in list", "no kernel"):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            mod = tmp / "root/usr/lib/modules/7.9.9-test.fc45.x86_64"
            mod.mkdir(parents=True)
            if case != "no kernel":
                (mod / "vmlinuz").write_bytes(pe)
            (mod / "initramfs.img").write_bytes(b"initramfs")
            entry = {"image": "tgos", "kernel_version": mod.name, "vmlinuz_sha256": hashlib.sha256(pe).hexdigest(),
                     "vmlinuz_authenticode_sha256": authenticode_digest(pe).hex(),
                     "initrd": [{"sha256": hashlib.sha256(b"initramfs").hexdigest()}], "releases": ["9.9.9"],
                     "withdrawn": ""}
            if case == "initrd changed":
                entry["initrd"] = [{"sha256": "00" * 32}]
            entries = [entry] + ([{"image": "broken"}] if case == "bad entry in list" else [])
            lst = tmp / "boot-files.json"
            lst.write_text("{" if case == "list unreadable" else
                           json.dumps({"format": "tgos-boot-files/1", "entries": entries}))
            py = (code.replace('"/usr/lib/tgos/src"', repr(str(repo / "src")))
                      .replace('"/usr/lib/tgos/data/reference/boot-files.json"', repr(str(lst)))
                      .replace('Path("/")', f"Path({str(tmp / 'root')!r})"))
            assert py.count(str(tmp / "root")) == 2 and str(lst) in py, py
            (tmp / "gate.py").write_text(py)
            variant = "deck" if case == "unknown variant" else "desktop"
            script = (f'set -xeuo pipefail\nTGOS_VARIANT={variant}\n'
                      f'TGOS_VARIANT="$TGOS_VARIANT" python3 -I -B - < {tmp / "gate.py"} | tee {tmp / "out.txt"}\n'
                      'echo GATE-PASSED\n')
            r = subprocess.run(["bash", "-c", script], capture_output=True, text=True)
            stopped = "GATE-PASSED" not in r.stdout
            err = [ln for ln in r.stderr.splitlines() if not ln.startswith("+")]
            rows.append(f"{case}: bash exit {r.returncode}, build {'STOPPED' if stopped else 'continues'}; "
                        f"stdout: {r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ''!r}; "
                        f"stderr: {(err[-1] if err else '')[:160]!r}")
    print("\n".join(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
