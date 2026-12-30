"""A unit test that skips itself must have a reason that is on the list, in the release run as in the workflow (D-487)."""
import importlib.util
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
TOOL = REPO / "tools" / "skips.py"
spec = importlib.util.spec_from_file_location("skips", TOOL)
skips = importlib.util.module_from_spec(spec)
spec.loader.exec_module(skips)

RELEASE_RUN = (REPO / "evidence/M4/0.1.10/unit-tests.txt").read_text(encoding="utf-8")


def run(tmp_path, log: str) -> subprocess.CompletedProcess:
    (tmp_path / "log").write_text(log, encoding="utf-8")
    return subprocess.run([sys.executable, "-I", str(TOOL), str(tmp_path / "log")], capture_output=True, text=True)


def allowed(log: str) -> str:
    """The same record without the tests that needed node, just, dash or shasum."""
    return "\n".join(ln for ln in log.splitlines() if not re.search(r"^SKIPPED .*(node|just is not|dash|shasum)", ln)).replace("33 skipped", "8 skipped")


def test_the_release_run_of_0_1_10_left_out_25_tests(tmp_path):
    r = run(tmp_path, RELEASE_RUN)
    named = [int(n) for n in re.findall(r"^(\d+) skipped: ", r.stdout, re.M)]
    assert r.returncode == 1 and sum(named) == 25 and "needs node to run the polkit rules" in r.stdout and "tests/allowed-skips.txt" in r.stderr
    r = run(tmp_path, allowed(RELEASE_RUN))
    assert r.returncode == 0, r.stdout
    assert run(tmp_path, "....\n4 passed in 0.10s\n").returncode == 0


@pytest.mark.parametrize("log, why", [
    ("", "no line at its end"), ("....s\n", "no line at its end"), ("33 skipped in 1.00s\n", "no line at its end"),
    (allowed(RELEASE_RUN).replace("8 skipped", "9 skipped"), "9 tests skipped themselves, and the log names 8"),
    ("....\n5 passed, 2 skipped in 0.10s\n", "2 tests skipped themselves, and the log names 0"),                       # called without -rs
    ("2 passed, 2 xfailed in 0.08s\n", "2 xfailed: this project has no test"), ("1 passed, 3 deselected in 0.08s\n", "3 deselected: "),
    ("SKIPPED [1] tests/test_desktop_cache.py:142: mkfs.btrfs is not installed\n3 passed, 1 skipped in 0.10s\n", "1 skipped: tests/test_desktop_cache.py:142"),
    ("SKIPPED [1] tests/x.py:1: the network is down\n3 passed, 1 skipped in 0.10s\n", "1 skipped: tests/x.py:1: the network is down"),
])
def test_a_log_that_does_not_name_what_was_left_out_fails(tmp_path, log, why):
    r = run(tmp_path, log)
    assert r.returncode == 1 and why in r.stdout, r.stdout


def test_what_pytest_prints_is_what_the_tool_reads(tmp_path):
    (tmp_path / "test_it.py").write_text("import pytest\n\ndef test_a(): pass\n\n@pytest.mark.parametrize('x', [1, 2])\ndef test_b(x): pytest.skip('no node here')\n"
                                         "\ndef test_c(): pytest.skip('CAP_SYS_RAWIO is not here')\n")
    for extra in ("-rs", "-rfEs"):
        log = subprocess.run([sys.executable, "-m", "pytest", "-q", extra, "-p", "no:cacheprovider", "--noconftest", "--rootdir", str(tmp_path), str(tmp_path / "test_it.py")],
                             capture_output=True, text=True, cwd=tmp_path).stdout
        assert [p.split(" skipped: ")[0] for p in skips.problems(log)] == ["2"], log


def test_every_reason_on_the_list_belongs_to_a_test():
    source = "\n".join(p.read_text(encoding="utf-8") for d in ("tests", "bench/tests") for p in (REPO / d).glob("test_*.py") if p != Path(__file__).resolve())
    assert len(skips.reasons()) == 11 and [r for r in skips.reasons() if r not in source] == []


def test_the_workflow_and_the_release_run_ask_the_tool():
    workflow = (REPO / ".github/workflows/tests.yml").read_text(encoding="utf-8")
    assert "pytest -q -rs " in workflow and "python3 -I tools/skips.py /tmp/tests.log ||" in workflow
    build = (REPO / "lab/release-build.sh").read_text(encoding="utf-8")
    step = build[build.index("if (( TESTS )); then"):build.index("SNAPDIR=")]
    assert " -rfEs " in step and 'python3 -I "$REPO/tools/skips.py" "$EV/unit-tests.txt" || die' in step
    container = (REPO / "lab/host-container/Containerfile").read_text(encoding="utf-8")
    assert all(re.search(rf"\s{p}\s", container) for p in ("nodejs", "just", "dash", "perl-Digest-SHA"))
    # Fedora's gcc comes without the libraries behind -fsanitize: 48 tests failed in the first try of step 1 in this container (E-970)
    compiled = "".join(p.read_text(encoding="utf-8") for p in (REPO / "tests").glob("test_*.py") if p != Path(__file__).resolve())
    assert "-fsanitize=address,undefined" in compiled and all(re.search(rf"\s{p}\s", container) for p in ("gcc", "libasan", "libubsan"))


BROKEN = "...FE\nSome output\nFAILED tests/test_a.py::test_one - assert 1 == 2\nERROR tests/test_b.py::test_two\n" + "SKIPPED [1] tests/test_c.py:1: root can search any folder\n" * 40 + "1 failed, 5 passed, 40 skipped, 1 error in 9.99s\n"


# What the workflow installs for the tests (Debian's packages and Python's), and the package of Fedora that brings the same. None: Fedora's container has it without being asked.
IN_FEDORA = {"udev": "systemd", "libegl1": "gtk4", "libgl1": "gtk4", "libxkbcommon0": "gtk4", "libfontconfig1": "gtk4", "libglib2.0-0t64": "gtk4", "libdbus-1-3": "qt6-qtdeclarative",
             "desktop-file-utils": None, "fdisk": "util-linux", "grub-common": "grub2-tools", "ntfs-3g": "ntfs-3g", "qemu-utils": "qemu-img", "systemd-cryptsetup": "cryptsetup",
             "pytest": "python3-pytest", "pytest-xdist": None, "cryptography": "python3-cryptography", "pyyaml": "python3-pyyaml", "pykickstart": "python3-kickstart",
             "rust-just": "just", "PySide6-Essentials": "qt6-qtdeclarative"}


def missing(workflow: str, container: str) -> set[str]:
    install = lambda command: re.search(command + r" ((?:.*\\\n)*.*)", workflow)[1]                                               # noqa: E731
    asked = re.sub(r"`#[^`]*`|(?<=\s)#.*|\\\n", " ", "\n".join(map(install, ("apt-get install", "pip install")))).split()
    there = set(re.search(r"^RUN dnf -y install (.*?)&& dnf clean all", container, re.S | re.M)[1].split())
    names = {re.sub("==.*", "", word) for word in asked if not word.startswith("-")}
    return {name for name in names if (package := IN_FEDORA.get(name, name)) and package not in there}


def test_the_container_of_the_release_run_has_what_the_workflow_installs():
    """Else a pull request passes and the release run stops at its first step, because tests were left out: 170 tests of memory cards needed exfatprogs, which only the workflow had."""
    workflow, container = ((REPO / f).read_text(encoding="utf-8") for f in (".github/workflows/tests.yml", "lab/host-container/Containerfile"))
    assert missing(workflow, container) == set(), "add it to lab/host-container/Containerfile, or its name in Fedora to IN_FEDORA above"
    assert missing(workflow, container.replace(" exfatprogs ", " ")) == {"exfatprogs"} and missing(workflow.replace(" jq ", " jq a-new-one ").replace(" pyyaml ", " pyyaml another==1 "), container) == {"a-new-one", "another"}


@pytest.mark.parametrize("log, tests, code, says", [(allowed(RELEASE_RUN), 0, 0, ""), (RELEASE_RUN, 0, 1, "unit tests were left out"), (BROKEN, 1, 1, "unit tests failed")], ids=["good", "left out", "failed"])
def test_the_release_build_stops_when_a_test_was_left_out_or_failed(tmp_path, log, tests, code, says):
    """lab/release-build.sh itself, with --tests-only and stand-ins for the programs that it calls."""
    for name in ("lab", "tools", "tests", "src/tgos", "image", "bin"):
        (tmp_path / name).mkdir(parents=True)
    for name in ("lab/release-build.sh", "lab/lib.sh", "lab/bases.sh", "tools/skips.py", "tests/allowed-skips.txt", "src/tgos/__init__.py", "image/Containerfile"):
        (tmp_path / name).write_bytes((REPO / name).read_bytes())
    (tmp_path / "log").write_text(log)
    for name, does in {"podman": "exit 9", "skopeo": "exit 9", "rsync": "exit 9", "curl": "exit 0",
                       "python3": f'if [[ "$*" =~ ^-m\\ pytest\\ .*--basetemp=([^ ]*) ]]; then mkdir "${{BASH_REMATCH[1]}}"; truncate -s 1M "$_/x"; echo "${{BASH_REMATCH[1]}}" >"{tmp_path}/where"; cat "{tmp_path}/log"; exit {tests}; else exec "{sys.executable}" "$@"; fi'}.items():
        (tmp_path / "bin" / name).write_text(f"#!/bin/bash\n{does}\n")
        (tmp_path / "bin" / name).chmod(0o755)
    version = re.search(r'^__version__ = "(.*)"', (REPO / "src/tgos/__init__.py").read_text(), re.M)[1]
    kept = tmp_path / "evidence/M4" / version / "release.txt"
    kept.parent.mkdir(parents=True)
    kept.write_text("the record of a build\n")
    r = subprocess.run(["bash", str(tmp_path / "lab/release-build.sh"), "--tests-only"], capture_output=True, text=True,
                       env={"PATH": f"{tmp_path}/bin:/usr/bin:/bin:/usr/sbin:/sbin", "LAB_ROOT": str(tmp_path / "srv"), "HOME": str(tmp_path)})
    assert r.returncode == code, r.stdout + r.stderr
    assert says in r.stderr and ("error: unit tests" in r.stderr) is bool(code) and kept.exists()
    # what the tests wrote is gone, whatever came of them: /tmp is memory in the lab, and a whole PC has to fit beside it afterward
    where = Path((tmp_path / "where").read_text().strip())
    assert where.parent.parent == Path("/tmp") and "." not in str(where) and not where.parent.exists() and " MB; 0 MB are left" in r.stdout + r.stderr
    if tests:       # their names, also with more skipped tests than fit on a page
        assert r.stdout.startswith("FAILED tests/test_a.py::test_one - assert 1 == 2\nERROR tests/test_b.py::test_two\n1 failed, 5 passed")
