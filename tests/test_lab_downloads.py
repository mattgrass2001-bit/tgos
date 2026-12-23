"""The downloads in the middle of a release run (the installers' packages, Proton): one refused file must not end the run, and a test that ran must not get a second try.

UNIT level: the real code with stand-ins for bootc-image-builder, umu-run and ssh.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


def program(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/bash\n" + text)
    path.chmod(0o755)


@pytest.mark.parametrize("refused, why, builds, ok", [
    (0, "", 1, True), (1, "Status code: 503 for https://mirror.example/x", 2, True), (2, "error downloading https://mirror.example/x: curl: error 22", 3, True),
    (3, "Curl error (6): Couldn't resolve host name", 3, False), (1, "Downloading x.rpm\nNo space left on device", 1, False), (1, "org.osbuild.selinux: relabel failed", 1, False)])
def test_an_iso_build_whose_download_was_refused_is_tried_again_and_no_other(tmp_path, refused, why, builds, ok):
    source = (REPO / "lab/image-iso.sh").read_text()
    build_one = re.search(r"^REFUSED=.*?\n(build_one\(\) \{.*?^\}\n)", source, re.S | re.M)[0]
    script = f"""set -euo pipefail
BUILD={tmp_path}/build OUT={tmp_path}/out EVID={tmp_path}/evid IMAGE=x ISO_RETRY_WAIT=0
mkdir -p $BUILD/logs $OUT $EVID
log() {{ echo "[lab] $*" >&2; }}
die() {{ echo "error: $*" >&2; exit 1; }}
record() {{ echo "$1" >>$EVID/artifacts.txt; }}
manifest_summary() {{ echo summary; }}
bib() {{
  echo x >>{tmp_path}/builds; [[ -z $(ls "$2") ]] || {{ echo "half of an earlier build is still there"; exit 9; }}
  touch "$2/half"; (( $(wc -l <{tmp_path}/builds) > {refused} )) || {{ echo "$WHY"; return 1; }}
  echo "Build complete"; mkdir "$2/qcow2"; echo disk >"$2/qcow2/disk.qcow2"; echo {{}} >"$2/manifest-qcow2.json"
}}
{build_one}
build_one lab qcow2 cfg qcow2/disk.qcow2 final.qcow2
"""
    r = subprocess.run(["bash", "-c", script], capture_output=True, text=True, env={**os.environ, "WHY": why})
    assert (r.returncode == 0) == ok, r.stdout + r.stderr
    assert (tmp_path / "builds").read_text().count("x") == builds
    kept = sorted((tmp_path / "build/logs").glob("*.try*"))
    assert len(kept) == builds - 1 and all(why in p.read_text() for p in kept)
    if ok:
        assert (tmp_path / "evid/artifacts.txt").read_text() == "lab\n"          # one record: iso-check.sh takes the first one of an installer
        assert not (tmp_path / "evid/bib-lab-FAILED.txt").exists()
    else:
        assert not (tmp_path / "evid/artifacts.txt").exists() and "failed (rc=1)" in r.stderr


@pytest.mark.parametrize("refused, broken, calls, ok", [(0, "", 5, True), (2, "", 7, True), (3, "", 7, False), (99, "", 7, False), (0, "d3d9_tri", 5, False), (0, "d3d12_tri", 5, False)])
def test_proton_is_downloaded_again_and_a_test_that_failed_is_not_run_again(tmp_path, refused, broken, calls, ok):
    home, bins, exes = tmp_path / "home", tmp_path / "bin", tmp_path / "exes"
    exes.mkdir(), home.mkdir()
    program(bins / "umu-run", f"""
echo "$1" >>{tmp_path}/calls
(( $(wc -l <{tmp_path}/calls) > {refused} )) || {{ echo "HTTP Error 503" >&2; exit 1; }}
mkdir -p ~/.local/share/Steam/compatibilitytools.d/GE-Proton1 ~/.local/share/umu/steamrt4
echo "1 GE-Proton1" >~/.local/share/Steam/compatibilitytools.d/GE-Proton1/version; echo "steamrt4 4" >~/.local/share/umu/steamrt4/VERSIONS.txt
[[ $1 == */{broken or "none"}.exe ]] || echo 'TGOS-DX {{"result": "pass"}}'
""")
    for name in ("systemd-detect-virt", "rpm"):
        program(bins / name, "echo x\n")
    code = f"import sys, time; time.sleep = lambda s: None; sys.path.insert(0, {str(REPO / 'bench/guest')!r}); sys.argv[0] = 'proton_dx.py'; import proton_dx; sys.exit(proton_dx.main())"
    r = subprocess.run([sys.executable, "-B", "-c", code, "--exes", str(exes), "--out", str(tmp_path / "protected.json")], capture_output=True, text=True,
                       env={**os.environ, "HOME": str(home), "PATH": f"{bins}:{os.environ['PATH']}"})
    doc = json.loads((tmp_path / "protected.json").read_text())
    assert (r.returncode == 0) == doc["ok"] == ok, r.stdout + r.stderr
    assert (tmp_path / "calls").read_text().count(".exe") == calls
    assert doc["downloads_tried_again"] == min(refused, 2)
    assert len(list((tmp_path / "protected-logs").glob("download-*.stderr.txt"))) == min(refused, 2)      # why the first tries failed stays with the records


def test_a_proton_without_its_runtime_is_not_whole():
    text = (REPO / "bench/guest/proton_dx.py").read_text()
    assert "installed(PROTONS) and installed(RUNTIMES)" in text


@pytest.mark.parametrize("answers, ends, waits", [(["running"], 0, 0), (["", "degraded"], 0, 1), (["stopping", "", "running"], 0, 2), (["", "", ""], 1, 3), (["starting"] * 3, 1, 3)])
def test_the_installation_is_read_when_its_start_is_over(tmp_path, answers, ends, waits):
    """Bazzite's first start may restart once by itself, also after ssh is up: then the connection breaks off without an answer."""
    source = (REPO / "lab/image-install-test.sh").read_text()
    part = re.search(r"^for _ in 1 2 3; do\n  state=.*?^echo \"the installed system's start: .*?\n", source, re.S | re.M)[0]
    assert "timeout 700 " in part and "--wait'" in part                       # on the PC, because a VM that is reset leaves ssh waiting; and until the start is over
    program(tmp_path / "lab/vm-ssh.sh", f"""
n=$(cat {tmp_path}/n 2>/dev/null || echo 0); echo $((n + 1)) >{tmp_path}/n
case $n in {" ".join(f"{i}) a={a};;" for i, a in enumerate(answers))} esac
[[ -n $a ]] || exit 255; echo "$a"; [[ $a == running ]]
""")
    r = subprocess.run(["bash", "-c", f'set -euo pipefail; REPO={tmp_path} VM=x; wait_ssh() {{ echo waited; }}; sleep() {{ :; }}\n{part}'], capture_output=True, text=True)
    assert r.returncode == ends and r.stdout.count("waited\n") == waits, r.stdout + r.stderr
    assert r.stdout.endswith(f"the installed system's start: {'not over: ' * ends}{answers[-1] or 'no answer'}\n")


def test_step_five_counts_only_what_this_run_made():
    text = re.sub(r"(^|\s)#.*", "", (REPO / "lab/release-all.sh").read_text())
    step = text[text.index("5. Proton and dashboard on the installed system"):text.index("6. the digests for GitHub")]
    clean = step.index('rm -rf "$REPO/evidence/M7/proton-tgos-$VER" "$REPO/evidence/dashboard/screens/tgos-$VER-protected" "$REPO/evidence/dashboard/screens/tgos-$VER-general"')
    assert clean < step.index('"$L/proton-test.sh"')
    assert step.index("tgos.mode=general /proc/cmdline") < step.index("shots general")                    # another boot id alone is not another mode


@pytest.mark.parametrize("late", [False, True])
def test_the_cleanup_is_held_back_until_greenboot_has_named_a_version_and_no_longer(tmp_path, late):
    """lab/rpmostree-shutdown-test.sh, step 4: with eight fixed seconds the next start took another way than the one the test is about."""
    source = (REPO / "lab/rpmostree-shutdown-test.sh").read_text()
    part = re.search(r"^mkdir -p \$\{HOLD%/\*\}\n.*?(?=^systemctl daemon-reload)", source, re.S | re.M)[0]
    program(tmp_path / "bin/systemctl", f"cat {REPO}/image/files/usr/lib/systemd/system/uupd.service.d/*.conf\n")
    program(tmp_path / "bin/journalctl", f"echo Stopping; sleep 0.5; echo ' INFO  greenboot > Setting rollback trigger for deployment: aa'; date +%s.%N >{tmp_path}/said; exec sleep 30\n")
    env = {**os.environ, "PATH": f"{tmp_path}/bin:{os.environ['PATH']}"}
    write = f"HOLD={tmp_path}/run/hold.conf LATE={tmp_path}/run/late.sh; late={'$LATE' if late else ''}\ncat <<EOF\n{part}EOF\n"
    r = subprocess.run(["bash", "-c", f"{{ {write} }} | bash -s"], capture_output=True, text=True, env=env)
    assert r.returncode == 0 and not r.stderr, r.stderr
    stops = [ln for ln in (tmp_path / "run/hold.conf").read_text().splitlines() if ln.startswith("ExecStopPost=")]
    if not late:
        assert not stops                                                         # the update's own lines hold
        return
    assert stops[:2] == ["ExecStopPost=", f"ExecStopPost=-/usr/bin/bash {tmp_path}/run/late.sh"]
    assert [ln.split()[0].rpartition("/")[2] for ln in stops[2:]] == ["tgos-failed-updates", "tgos-update-kargs"]
    began = time.monotonic()
    assert subprocess.run(["bash", str(tmp_path / "run/late.sh")], env=env, stdout=subprocess.DEVNULL).returncode == 0
    assert 0.4 < time.monotonic() - began < 5
