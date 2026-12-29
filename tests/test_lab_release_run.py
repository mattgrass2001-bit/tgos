"""The release run on GitHub's machines (lab/github/release-run.sh, .github/workflows/lab-release.yml): that a failed run is a failed job, and that its records are kept whole.

UNIT level: the script runs in a small copy of the repository's folders, with a stand-in for the lab's container. The run itself is VIRTUAL and stands in docs/build-and-test.md.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
WORKFLOW = (REPO / ".github/workflows/lab-release.yml").read_text()
needs_tools = pytest.mark.skipif(not all(map(shutil.which, ("git", "zstd", "tar", "split"))), reason="needs git, zstd, tar and split")


@pytest.fixture
def copy(tmp_path):
    top = tmp_path / "repo"
    for f in ("lab/github/release-run.sh", ".gitignore"):
        (top / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / f, top / f)
    (top / "lab/host-container.sh").write_text('#!/bin/bash\necho "the lab: $*"\n')
    (top / "lab/host-container.sh").chmod(0o755)
    (top / "src/tgos").mkdir(parents=True)
    (top / "src/tgos/__init__.py").write_text('__version__ = "9.8.7"\n')
    (top / "evidence").mkdir()
    (top / "evidence/old.txt").write_text("as it was\n")
    (top / "evidence/changed.txt").write_text("as it was\n")
    (top / "evidence/gone.txt").write_text("as it was\n")
    git = ("git", "-c", "user.name=x", "-c", "user.email=x@x.invalid", "-c", "init.defaultBranch=x")
    for words in (("init", "-q"), ("add", "-A"), ("commit", "-qm", "x")):
        subprocess.run([*git, *words], cwd=top, check=True)
    (tmp_path / "lab").mkdir()
    return top


def script(top: Path, *words: str) -> subprocess.CompletedProcess:
    return subprocess.run(["bash", str(top / "lab/github/release-run.sh"), *words], capture_output=True, text=True, env={**os.environ, "TGOS_LAB_DIR": str(top.parent / "lab")})


@needs_tools
@pytest.mark.parametrize("rc", [0, 7])
def test_the_run_ends_as_the_release_script_did_and_its_whole_output_is_kept(copy, rc):
    """The output goes through tee: without care a run that stopped would be a green job."""
    (copy / "lab/host-container.sh").write_text(f'#!/bin/bash\necho "in the lab: $*"; echo "an error" >&2; exit {rc}\n')
    (copy / "lab/host-container.sh").chmod(0o755)
    r = script(copy, "run", "9.8.6")
    log = (copy / "evidence/M5/9.8.7/release-run.log").read_text()
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=copy, capture_output=True, text=True).stdout.strip()
    assert r.returncode == rc, r.stdout + r.stderr
    assert re.search(r"^##### TIME start: release-all.sh --from m6-protected-9\.8\.6, .*commit " + head, log), log
    assert re.search(r"in the lab: run env LAB_CONTAINER_MARK=/none BIB_CPUS=0-\d+ lab/release-all.sh --from m6-protected-9\.8\.6\nan error\n##### [\d:]+ chain exit " + str(rc) + r"\n\Z", log), log


REFUSED = "FAIL  after five minutes: no service failed: degraded, failed: lab-fails.service"


@pytest.mark.parametrize("stages, broken, said, rc", [(0, 1, REFUSED, 0), (1, 1, REFUSED, 1), (0, 0, "PASS  after five minutes: no service failed: running", 1),
                                                      (0, 1, "FAIL  after five minutes: no service failed: degraded, failed: other.service", 1)])
def test_a_rehearsal_passes_only_when_its_stages_do_and_a_broken_service_is_refused(copy, stages, broken, said, rc):
    """The words release-stages of lab/github/request.txt. The stand-in for the lab answers for the two runs of lab/release-test.sh: the stages, and then the PC with a service that fails."""
    (copy / "lab/host-container.sh").write_text(f"""#!/bin/bash
echo "in the lab: $*"
case "$*" in
  *"rehearsal-data"*) mkdir -p "{copy}/evidence/M4/9.8.7"; echo "the record" >"{copy}/evidence/M4/9.8.7/release.txt" ;;
  *"--stages runtime") echo "{said}" >"{copy}/evidence/M5/9.8.7/judged-restarts.txt"; exit {broken} ;;
  *"lab/release-test.sh"*) mkdir -p "{copy}/evidence/M5/9.8.7"; echo "RESULT: of the stages" >"{copy}/evidence/M5/9.8.7/judged-restarts.txt"; exit {stages} ;;
esac
""")
    (copy / "lab/host-container.sh").chmod(0o755)
    r = script(copy, "rehearse", "9.8.6", "update", "runtime", "nvidia-update", "broken-service")
    assert r.returncode == rc, r.stdout + r.stderr
    assert "lab/release-test.sh 9.8.7 --from m6-protected-9.8.6 --stages update,runtime,nvidia-update\n" in r.stdout and " x 9.8.7 tgos tgos-nvidia\n" in r.stdout
    assert "RESULT: of the stages" in r.stdout and said in r.stdout and "==> end of rehearsal.tar.xz <==" in r.stdout, "both runs' records are in the log"


@needs_tools
def test_the_records_hold_every_new_and_changed_file_and_the_installer_comes_in_parts(copy, tmp_path):
    (copy / "evidence/changed.txt").write_text("other\n")
    (copy / "evidence/gone.txt").unlink()                                 # release-build.sh deletes an earlier candidate's release.txt before it starts
    (copy / "evidence/new folder").mkdir()
    (copy / "evidence/new folder/a.txt").write_text("new\n")
    images = tmp_path / "lab/images/tgos"
    images.mkdir(parents=True)
    iso = images / "tgos-45.1-tgos.9.8.7-x86_64-installer.iso"
    iso.write_bytes(b"x" * 1000)
    Path(f"{iso}.sha256").write_text(f"{hashlib.sha256(iso.read_bytes()).hexdigest()}  {iso.name}\n")
    (images / "tgos-45.1-tgos.9.8.7-x86_64-LAB-unattended.iso").write_bytes(b"never")
    logs = tmp_path / "lab/vms/tgos-dev/logs"
    logs.mkdir(parents=True)
    (logs / "serial.log").write_bytes(b"x" * 50_000_000)
    writer = subprocess.Popen(["bash", "-c", f"while :; do echo more >>'{logs}/serial.log'; done"])      # a VM that still runs when a step's time is up: tar says "file changed as we read it"
    try:
        r = script(copy, "keep", str(tmp_path / "kept"))
    finally:
        writer.kill()
        writer.wait()
    assert r.returncode == 0, r.stderr
    kept = tmp_path / "kept"
    logs_kept = subprocess.run(f"zstd -dc '{kept}/lab-logs.tar.zst' | tar -xOf - ./lab-journal.log", shell=True, capture_output=True, text=True, check=True).stdout
    assert logs_kept == "the lab: run journalctl --no-pager\n"
    names = subprocess.run(f"zstd -dc '{kept}/evidence.tar.zst' | tar -tf -", shell=True, capture_output=True, text=True, check=True).stdout.split("\n")
    assert sorted(filter(None, names)) == ["evidence/changed.txt", "evidence/new folder/a.txt"] and (kept / "deleted.txt").read_text() == "evidence/gone.txt\n"
    assert sorted(p.name for p in kept.glob("*.iso*")) == [f"{iso.name}.part1", f"{iso.name}.sha256"]               # and not the one that wipes a disk without asking
    assert b"".join(p.read_bytes() for p in sorted(kept.glob("*.part*"))) == iso.read_bytes()


def test_the_workflow_reads_only_and_takes_a_version_or_names_of_tests_and_nothing_else():
    assert re.search(r"^permissions:\n  contents: read\n\njobs:", WORKFLOW, re.M) and "secrets." not in WORKFLOW and "persist-credentials: false" in WORKFLOW
    assert all(re.fullmatch(r"actions/[a-z-]+@[0-9a-f]{40}", x) for x in re.findall(r"uses: (\S+)", WORKFLOW))
    assert 'branches: ["wip/**", "release/**", "claude/**"]' in WORKFLOW and "${{" not in "".join(re.findall(r"^ +run: (?!\|)(.*)$", WORKFLOW, re.M))      # names go in through the environment
    assert "    needs: plan\n    if: needs.plan.outputs.parts != ''\n" in WORKFLOW                    # with comments only the run is shown as skipped, and not as passed
    for wire in ("      parts: ${{ steps.old.outputs.parts }}\n", "      tests: ${{ steps.old.outputs.tests }}\n", "        include: ${{ fromJSON(needs.plan.outputs.parts) }}\n",
                 "          TESTS: ${{ needs.plan.outputs.tests }}\n", "        run: sudo bash lab/github/release-run.sh after $TESTS\n"):
        assert wire in WORKFLOW                                            # what the plan says reaches the machines
    body = re.search(r"name: The version before\n.*?run: \|\n(.*?)\n  release-run:", WORKFLOW, re.S)[1]
    both = '[{"part":"run","name":"release run"},{"part":"after","name":"the tests after it"}]'
    after = '[{"part":"after","name":"the tests after it"}]'
    for text, rc, out in (("# a comment\n", 0, "old=\nparts=\ntests=\n"), ("# a comment\n0.1.9\n", 0, f"old=0.1.9\nparts={both}\ntests=\n"),
                          ("after rpmostree-shutdown-test\n", 0, f"old=\nparts={after}\ntests=rpmostree-shutdown-test\n"),
                          ("after security-suite\n", 0, f"old=\nparts={after}\ntests=security-suite\n"),
                          ("after count-starts-test updates-back-test\n", 0, f"old=\nparts={after}\ntests=count-starts-test updates-back-test\n"),
                          ("0.1.9; id\n", 1, ""), ("0.1.8\n0.1.9\n", 1, ""), ("after\n", 1, ""), ("after id\n", 1, ""), ("after count-starts-test;id\n", 1, ""),
                          ("0.1.9\nafter count-starts-test\n", 1, ""), ("after count-starts-test\nid\n", 1, "")):
        with_file = f"d=$(mktemp -d); cd $d; mkdir -p lab/github; printf %s {json.dumps(text)} | sed 's/\\\\n/\\n/g' >lab/github/release.txt; export GITHUB_OUTPUT=$d/out; touch out\n"
        r = subprocess.run(["bash", "-e", "-o", "pipefail", "-c", with_file + re.sub(r"^          ", "", body, flags=re.M) + "\ncat out"], capture_output=True, text=True)
        assert r.returncode == rc and (rc or r.stdout == out), (text, r.stdout, r.stderr)


@needs_tools
def test_the_tests_after_a_run_are_all_three_or_those_that_are_named(copy):
    """All that are asked for run, also after one that fails, and the job fails then."""
    (copy / "lab/host-container.sh").write_text('#!/bin/bash\necho "in the lab: ${*:4}"; [[ $* != *count-starts* ]]\n')
    of = lambda *names: "".join(f"in the lab: bash lab/{n}.sh --from m6-protected-9.8.7 localhost/tgos:9.8.7\n" for n in names)
    for words, names, rc in (((), ("count-starts-test", "updates-back-test", "rpmostree-shutdown-test"), 1), (("rpmostree-shutdown-test",), ("rpmostree-shutdown-test",), 0)):
        r = script(copy, "after", *words)
        assert "".join(x + "\n" for x in r.stdout.split("\n") if x.startswith("in the lab")) == of(*names) and r.returncode == rc, r.stdout + r.stderr
        assert ("FAILED: count-starts-test\n" in r.stdout) == (rc == 1)


@needs_tools
@pytest.mark.parametrize("rc", [0, 1])
def test_the_security_suite_runs_only_when_it_is_named_and_its_failure_fails_the_job(copy, rc):
    (copy / "lab/host-container.sh").write_text(f'#!/bin/bash\necho "in the lab: ${{*:4}}"; [[ $* != *--stages* ]] || exit {rc}\n')
    r = script(copy, "after", "security-suite")
    lists, suite = [x for x in r.stdout.split("in the lab: ") if "suite" in x][-2:]
    assert "/usr/lib/tgos/data" in lists and 'VERIFIER_DATA="$d" lab/verifier-start.sh 8080' in lists and "x 9.8.7" in lists       # the verifier knows this build's initrd
    assert suite.split("\n")[0] == "lab/release-test.sh 9.8.7 --stages suite"
    assert r.returncode == rc and ("FAILED: security-suite\n" in r.stdout) == (rc == 1), r.stdout + r.stderr
    assert "release-test.sh" not in script(copy, "after").stdout


@needs_tools
@pytest.mark.parametrize("broken, says", [("", ""), ("mark", "NOT READY: the files have no fs-verity"), ("greenboot", "NOT READY: the first start did not pass its check"),
                                          ("status", "NOT READY: not met_on_virtual_tpm")])
def test_the_pc_before_the_run_is_ready_or_the_job_fails(copy, broken, says):
    """The first version of the script took the snapshot in any state."""
    lab = copy / "lab"
    (lab / "host-container.sh").write_text('#!/bin/bash\ncd "${0%/lab/*}"; shift; export PATH="$PWD/lab/bin:$PATH"; exec "$@"\n')
    (lab / "bin").mkdir()
    for name in ("podman", "nproc", "sleep"):
        (lab / "bin" / name).write_text("#!/bin/bash\necho 4\n")
    for name in ("image-iso.sh", "image-validate.sh", "verifier-start.sh", "vm-start.sh", "vm-stop.sh"):
        (lab / name).write_text(f'#!/bin/bash\necho "{name} $*" >>"$PWD/did"\n')
    (lab / "vm-snapshot.sh").write_text('#!/bin/bash\necho "snapshot $*" >>"$PWD/did"\n')
    (lab / "vm-ssh.sh").write_text(f"""#!/bin/bash
case "$2" in
  *ostree.cfs*) echo "-rw-r--r-{'-' if broken == 'mark' else 'T'}. 1 root root 5 Dec 1 00:00 /ostree/deploy/default/deploy/x.0/.ostree.cfs" ;;
  *greenboot-success*) exit {3 if broken == 'greenboot' else 0} ;;
  *boot_id*) cat "$PWD/boots" 2>/dev/null || echo first ;;
  *reboot*) echo second >"$PWD/boots" ;;
  *"tgos status"*) exit {1 if broken == 'status' else 3} ;;
esac
""")
    for f in (*lab.glob("*.sh"), *(lab / "bin").iterdir()):
        f.chmod(0o755)
    (copy / "release").mkdir()
    (copy / "release/tested-images.json").write_text(json.dumps({"9.8.6": {"tgos": "sha256:" + "a" * 64}}))
    r = script(copy, "previous", "9.8.6")
    did = (copy / "did").read_text()
    assert says in r.stdout and (r.returncode == 0) == (not broken), r.stdout + r.stderr
    assert ("snapshot tgos-dev create m6-protected-9.8.6\n" in did) == (not broken)
    assert did.index("image-validate.sh create") < did.index("verifier-start.sh 8080")                 # the verifier trusts certificates that come with the first VM's TPM
    assert "the published 9.8.6 (sha256:aaaa" in (copy.parent / "lab/installed.log").read_text()


@needs_tools
@pytest.mark.parametrize("unit, scripts", [(0, 0), (1, 0), (0, 1)])
def test_what_step_1_checks_before_it_builds(copy, unit, scripts):
    """The publishing scripts need the tools image, which nothing else loads there; and the machine is gone afterward, so its log says why a test failed."""
    record = copy / "evidence/M4/9.8.7/unit-tests.txt"
    record.parent.mkdir(parents=True)
    record.write_text("E       AssertionError: a reason\nld: cannot find libasan.so\nFAILED tests/test_a.py::test_one\nSKIPPED [1] tests/test_c.py:1: why\n1 failed, 5 passed, 1 skipped in 9.99s\n")
    (copy / "lab/host-container.sh").write_text(f'#!/bin/bash\necho "in the lab: $*"\ncase "$*" in *--tests-only*) exit {unit} ;; *github-scripts-test*) exit {scripts} ;; esac\n')
    (copy / "lab/host-container.sh").chmod(0o755)
    r = script(copy, "tests")
    assert r.returncode == unit | scripts, r.stdout + r.stderr
    first, last = r.stdout.split("=== ")[1:]
    assert "release-build.sh --tests-only" in first and "a reason\n" in first and "cannot find libasan.so\n" in first and "SKIPPED [1] " in first and "1 failed, 5 passed" in first
    assert last.index('podman pull -q "$DESKTOP_BASE"') < last.index("lab/github-scripts-test.sh --out")
