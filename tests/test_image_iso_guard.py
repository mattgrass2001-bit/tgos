"""lab/image-iso.sh does not write over a released version's outputs by accident.

On 2026-12-15 (E-206) a developer build that still called itself 0.1.8 wrote under 0.1.8's names in the lab's image folder: it
replaced the 0.1.8 LAB ISO's .osbuild-manifest.json, and SHA256SUMS then listed the new file. guard_outputs stops such a run
before it builds anything, unless --replace is given or --out sends the outputs elsewhere. A version that is not released yet
(no release/<installer ISO>.sha256) is not guarded, so a release run's continuation can still build its own outputs again.

The tests run the script's own guard_outputs with stand-ins for lib.sh's die and log; they need bash only.
"""
import re
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "lab" / "image-iso.sh"
VERSION = "45.20261207-tgos.0.1.8"


def guard_source():
    src = SCRIPT.read_text(encoding="utf-8")
    return src[src.index("guard_outputs() {"):src.index("FINALS=()")]


def run_guard(tmp_path, names, *, released=True, replace=0, existing=(), evid=None):
    repo, out = tmp_path / "repo", tmp_path / "out"
    evid = evid or (tmp_path / "evidence-of-this-trial")
    (repo / "release").mkdir(parents=True)
    out.mkdir()
    if released:
        (repo / "release" / f"tgos-{VERSION}-x86_64-installer.iso.sha256").write_text("0" * 64 + "  x\n")
    for e in existing:
        (out / e).write_text("old output\n")
    script = ('die() { echo "DIE: $*" >&2; exit 1; }\nlog() { echo "LOG: $*" >&2; }\nset -euo pipefail\n'
              f'REPO="{repo}"; OUT="{out}"; EVID="{evid}"; VERSION="{VERSION}"; REPLACE={replace}\n'
              + guard_source() + '\nguard_outputs "$@"\necho GUARD-PASSED\n')
    r = subprocess.run(["bash", "-c", script, "bash", *names], capture_output=True, text=True)
    return r, out


ISO = f"tgos-{VERSION}-x86_64-installer.iso"
LAB_ISO = f"tgos-{VERSION}-x86_64-LAB-unattended.iso"
QCOW = f"tgos-{VERSION}-x86_64-LAB.qcow2"


@pytest.mark.parametrize("existing", [
    ISO,                                          # the released installer ISO itself
    f"{ISO}.sha256",
    f"{LAB_ISO}.osbuild-manifest.json",           # E-206's case: only the manifest was left in place
    f"{ISO}.bib",                                 # the interactive build's intermediate
    f"{ISO}.FAILED-firmware-check",               # the name a failed firmware check gives the ISO
])
def test_a_released_versions_outputs_stop_the_run(tmp_path, existing):
    r, out = run_guard(tmp_path, [ISO, LAB_ISO], existing=[existing])
    assert r.returncode == 1, r.stdout + r.stderr
    assert "GUARD-PASSED" not in r.stdout
    assert str(out / existing) in r.stderr
    assert "released version" in r.stderr and "--out DIR" in r.stderr and "--replace" in r.stderr
    assert (out / existing).read_text() == "old output\n"


def test_every_hit_is_named(tmp_path):
    r, out = run_guard(tmp_path, [ISO, LAB_ISO, QCOW], existing=[ISO, f"{LAB_ISO}.osbuild-manifest.json", f"{QCOW}.sha256"])
    assert r.returncode == 1
    for f in (ISO, f"{LAB_ISO}.osbuild-manifest.json", f"{QCOW}.sha256"):
        assert str(out / f) in r.stderr
    assert "the 3 file(s)" in r.stderr


def test_a_released_version_without_old_outputs_builds(tmp_path):
    r, _ = run_guard(tmp_path, [ISO, LAB_ISO], existing=["SHA256SUMS", "tgos-45.20261125-tgos.0.1.7-x86_64-installer.iso"])
    assert r.returncode == 0 and "GUARD-PASSED" in r.stdout, r.stderr


def test_replace_lets_it_write_over_and_says_so(tmp_path):
    r, _ = run_guard(tmp_path, [ISO], replace=1, existing=[ISO])
    assert r.returncode == 0 and "GUARD-PASSED" in r.stdout, r.stderr
    assert "--replace" in r.stderr and "1 file(s)" in r.stderr


def test_a_version_that_is_not_released_is_not_guarded_and_says_so(tmp_path):
    """A release run that continues from step 3 builds its own ISOs again; release/ gets the checksum only after the tag. A lab
    checkout without release/ (a dev branch that has not merged main) would not guard either, so the log says it (review)."""
    r, _ = run_guard(tmp_path, [ISO, LAB_ISO], released=False, existing=[ISO, f"{LAB_ISO}.osbuild-manifest.json"])
    assert r.returncode == 0 and "GUARD-PASSED" in r.stdout, r.stderr
    assert "not a released version in this checkout" in r.stderr


@pytest.mark.parametrize("evid_rel, stops", [
    ("evidence/M4/0.1.8/iso", True),            # the release run's own evidence folder of 0.1.8
    ("evidence/M4/0.1.8/iso/", True),
    ("evidence/M4/0.1.8/iso/../iso", True),
    ("evidence/M4", False),                     # the generic folder (in git, records of 0.1.0 and the prototype)
    ("evidence/M4/0.1.9/iso", False),
])
def test_the_released_versions_evidence_folder_is_guarded_too(tmp_path, evid_rel, stops):
    """The review found that EVID's files (manifest summaries, firmware checks, configs) were not guarded."""
    r, _ = run_guard(tmp_path, [ISO], evid=f"{tmp_path / 'repo'}/{evid_rel}")
    assert (r.returncode == 1) == stops, r.stderr
    if stops:
        assert "the release run's evidence of" in r.stderr


def test_replace_also_lets_the_evidence_folder_be_written(tmp_path):
    r, _ = run_guard(tmp_path, [ISO], replace=1, evid=f"{tmp_path / 'repo'}/evidence/M4/0.1.8/iso")
    assert r.returncode == 0 and "GUARD-PASSED" in r.stdout, r.stderr


def test_a_dangling_link_counts_as_existing(tmp_path):
    _, out = run_guard(tmp_path, [ISO], existing=[])
    (out / ISO).symlink_to(tmp_path / "nowhere")
    r, _ = run_guard_again(tmp_path, [ISO])
    assert r.returncode == 1 and str(out / ISO) in r.stderr


def run_guard_again(tmp_path, names):
    """Runs the guard on the folders that run_guard made, without making them again."""
    repo, out = tmp_path / "repo", tmp_path / "out"
    script = ('die() { echo "DIE: $*" >&2; exit 1; }\nlog() { echo "LOG: $*" >&2; }\nset -euo pipefail\n'
              f'REPO="{repo}"; OUT="{out}"; EVID="{tmp_path / "ev"}"; VERSION="{VERSION}"; REPLACE=0\n' + guard_source() + '\nguard_outputs "$@"\necho GUARD-PASSED\n')
    return subprocess.run(["bash", "-c", script, "bash", *names], capture_output=True, text=True), out


# --- the script's main flow -------------------------------------------------------------------------------------------------

def main_flow():
    src = SCRIPT.read_text(encoding="utf-8")
    return src, src[src.index("FINALS=()"):]


def test_the_guard_runs_before_anything_is_built():
    src, _ = main_flow()
    call = src.index('guard_outputs "${FINALS[@]}"')
    assert re.search(r'^guard_outputs "\$\{FINALS\[@\]\}"$', src, re.M), "the call must stand alone, not with || or &&"
    assert call < src.index("  build_one qcow2-lab") and call < src.index("  make_interactive_cfg\n  build_one")
    assert call < src.index('echo "# $(date -u +%Y-%m-%dT%H:%M:%SZ) lab/image-iso.sh:')


def test_the_guarded_names_are_the_names_the_builds_write():
    """FINALS must list exactly the FINAL_NAME arguments of the build_one calls, or the guard looks at the wrong files."""
    src, _ = main_flow()
    finals = set(re.findall(r'FINALS\+=\("([^"]+)"\)', src))
    calls = re.findall(r'build_one \S+ \S+ "\$\w+" \S+ "([^"]+)"', src)
    expanded = set()
    for c in calls:
        if c.startswith("$name"):        # the unattended ISO: tgos-$VERSION or, with --stock, stock-bazzite-$VERSION
            expanded |= {c.replace("$name", "tgos-$VERSION"), c.replace("$name", "stock-bazzite-$VERSION")}
        else:
            expanded.add(c)
    assert finals == expanded, (finals, expanded)


def test_out_and_replace_are_options():
    src = SCRIPT.read_text(encoding="utf-8")
    assert '--out) OUT_ARG="${2:?--out DIR}"; shift 2 ;;' in src and "--replace) REPLACE=1; shift ;;" in src
    # --out wins over --stock's folder, and is set before the folder is made
    out_line = src.index('[[ -z "$OUT_ARG" ]] || OUT="$OUT_ARG"')
    assert src.index('(( ! STOCK )) || OUT="$LAB_IMAGES/stock-bazzite"') < out_line < src.index('mkdir -p "$OUT"')
    assert "[--out DIR] [--replace]" in src.splitlines()[3]
