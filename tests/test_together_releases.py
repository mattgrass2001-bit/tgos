"""What a release may count as its own: the build, the edition and the kind of machine that a result was made with (cases 06 and 24 of evidence/together/README.md).

A version number does not name an image: 0.1.10 had several candidates and 0.1.9 four, and all of them called themselves by the final number. The first test runs lab/release-all.sh, lab/release-test.sh,
lab/release_judge.py and tools/tested-images.py whole and together, in a lab whose VMs, images and tools are stand-ins (tests/fake_release_lab.py), and reads what is recorded in release/tested-images.json, the list of
the images that GitHub signs. The others are about the last link, GitHub's own build, and about a lab result beside one of a real PC. UNIT: nothing is built and nothing starts.
"""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from fake_release_lab import EDITIONS, OLD, VER, FakeLab, digests, image, registry_digest, with_states

REPO = Path(__file__).resolve().parents[1]


# --- case 06: two good builds with one version number --------------------------------------------------------------------------------------------------------------------------------

def test_only_the_build_and_the_edition_that_passed_are_recorded(tmp_path):
    """Build A passes the whole release test and stops at the installer. From there on, one after the other:
    1. one edition alone is another build's, everywhere (storage, lab registry, record of the build): the other edition's pass does not carry it;
    2. build B has only its update stage tested. The folder and summary.txt then hold a passed result of every stage, with the right version number, and the release still does not go on;
    3. B's own runs are complete (the control): the release goes through and B's two images are recorded;
    4. build A passes everything too, under the same number: the record stays B's, and A needs a number of its own."""
    lab, start = FakeLab(REPO, tmp_path), ("--from", f"m6-protected-{OLD}")
    others = ("fallback", "runtime", "suite", "leave", "nvidia", "nvidia-update")

    def said(r: subprocess.CompletedProcess) -> str:
        return r.stdout[-1500:] + r.stderr[-1500:]

    def put(edition: str, build: str) -> None:
        old, new = (lab.root / "world" / f"storage-{edition}").read_text(), image(build, edition)
        lab.say(f"storage-{edition}", new)
        lab.say(f"registry-{edition}", new)
        for f in (lab.m4 / "release.txt", lab.m4 / "helper.txt"):
            f.write_text(f.read_text().replace(old, new).replace(old[:12], new[:12]).replace(registry_digest(old), registry_digest(new)))

    def does_not_go_on() -> None:
        r = lab.script("release-all.sh", "--start-at", "3")
        assert r.returncode != 0 and "these images have not passed step 2" in r.stderr and "3. ISOs" not in r.stderr, said(r)
        assert lab.recorded() == {}
    r = lab.script("release-all.sh", *start, build="A", breaks="iso")
    assert r.returncode != 0 and "3. ISOs" in r.stderr and lab.recorded() == {}, said(r)
    assert lab.judged_stages() == (0, dict.fromkeys(("update", *others), True))

    for edition in EDITIONS:                                                             # 1.
        put(edition, "B")
        does_not_go_on()
        put(edition, "A")

    assert lab.script("release-build.sh", build="B").returncode == 0                     # 2.
    r = lab.script("release-all.sh", "--start-at", "2", "--stages", "update", *start)
    assert r.returncode != 0 and (lab.m5 / "summary.txt").read_text().count("RELEASE TEST: PASS") == 2, said(r)      # B's run itself had no failure
    for f in ("fallback.txt", "judged-fallback.txt", "judged-suite.txt", "judged-leave.txt", "judged-nvidia.txt", "judged-nvidia-update.txt"):
        assert (lab.m5 / f).exists(), f"{f} of the other build is not in the folder: this test shows nothing"
    assert lab.judged_stages() == (1, {"update": True} | dict.fromkeys(others, False))
    does_not_go_on()

    r = lab.script("release-all.sh", "--start-at", "2", "--stages", ",".join(others), *start)        # 3.
    assert r.returncode == 0 and "every step passed" in r.stderr, said(r)
    assert lab.judged_stages()[0] == 0 and lab.recorded() == digests("B")

    r = lab.script("release-all.sh", *start, build="A")                                  # 4.
    assert r.returncode != 0 and f"{VER} is already recorded with other digests or keys: a published version never changes" in r.stderr, said(r)
    assert (lab.m5 / "release-test-passed.txt").read_text().split() == [w for n in EDITIONS for w in (n, image("A", n))]       # A did pass: the number is what is refused
    assert lab.recorded() == digests("B")


@pytest.mark.parametrize("edition", EDITIONS)
def test_github_does_not_publish_another_build_of_the_version(tmp_path, edition):
    """GitHub builds the images again and signs only the recorded ones. .github/scripts/build.sh for a tag: an image of another build with the same name and number fails, and so does the other edition's image. The
    recorded one passes before and after."""
    lab = FakeLab(REPO, tmp_path)
    scripts, work = lab.repo / ".github/scripts", tmp_path / "work"
    scripts.mkdir(parents=True)
    (scripts / "build.sh").write_text((REPO / ".github/scripts/build.sh").read_text())
    # common.sh without GitHub's machine: the container that builds and exports leaves the image that the test names
    (scripts / "common.sh").write_text(f"""set -euo pipefail
REPO='{lab.repo}' WORK='{work}' TOOLS=none VER={VER}
box() {{ mkdir -p "$WORK/oci/$NAME" && printf '{{"manifests": [{{"digest": "%s"}}]}}' "$BUILT" >"$WORK/oci/$NAME/index.json"; }}
sudo() {{ "$@"; }}
tested() {{ python3 -I "$REPO/tools/tested-images.py" show "$VER" "$1"; }}
""")
    (lab.repo / "tools/describe-image.py").write_text("")
    want = digests("A")
    subprocess.run(["python3", "-I", str(lab.repo / "tools/tested-images.py"), "add", VER, *(f"{n}={d}" for n, d in want.items())], check=True, timeout=30)

    def publish(built: str) -> tuple[int, str]:
        r = subprocess.run(["bash", str(scripts / "build.sh")], capture_output=True, text=True, timeout=60,
                           env={"PATH": f"{lab.bin}{os.pathsep}{os.environ['PATH']}", "NAME": edition, "VARIANT": "", "MUST_MATCH": "1", "BUILT": built, "GITHUB_STEP_SUMMARY": str(tmp_path / "page")})
        return r.returncode, r.stderr
    assert publish(want[edition]) == (0, "")
    for wrong in (digests("B")[edition], want[next(n for n in EDITIONS if n != edition)]):
        code, said = publish(wrong)
        assert code == 1 and "is not the image that passed the release test: nothing is published" in said
    assert publish(want[edition])[0] == 0


def test_a_service_that_fails_and_an_nvidia_edition_that_does_not_update_stop_the_release(tmp_path):
    """D-485 and D-486 with the whole scripts: until 0.1.10 a version with a service that fails at each start went out, and nothing updated the published NVIDIA image."""
    lab, start = FakeLab(REPO, tmp_path), ("--from", f"m6-protected-{OLD}")
    r = lab.script("release-all.sh", *start, build="A", breaks="service nvidia-update")
    assert r.returncode != 0 and "3. ISOs" not in r.stderr and lab.recorded() == {}, r.stdout[-1500:]
    good = dict.fromkeys(("update", "fallback"), True)
    assert lab.judged_stages() == (1, good | dict.fromkeys(("runtime", "suite", "leave", "nvidia", "nvidia-update"), False))
    assert "security suite: RESULT: FAIL (a service failed in the start with which the stage began)" in (lab.m5 / "summary.txt").read_text()
    assert "after five minutes: no service failed: degraded, failed: some.service" in (lab.m5 / "judged-restarts.txt").read_text()
    r = lab.script("release-all.sh", "--start-at", "2", "--stages", "runtime,suite,leave,nvidia,nvidia-update", *start, breaks="iso")
    assert "3. ISOs" in r.stderr and lab.judged_stages()[0] == 0, r.stdout[-1500:]                         # the control
    r = lab.script("release-all.sh", "--start-at", "3", breaks="service")
    assert r.returncode != 0 and "5. " not in r.stderr and "its services NOT all started" in r.stdout and lab.recorded() == {}, r.stdout[-1500:]
    r = lab.script("release-all.sh", "--start-at", "3", breaks="general")
    assert r.returncode != 0 and "a service of the installed system failed in General mode" in r.stderr and lab.recorded() == {}, r.stderr[-1500:]
    assert lab.script("release-all.sh", "--start-at", "3").returncode == 0 and set(lab.recorded()) == set(EDITIONS)


# --- case 24: a lab result beside one of a real PC ----------------------------------------------------------------------------------------------------------------------------------

def load(name: str, file: str):
    spec = importlib.util.spec_from_file_location(name, REPO / file)
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


def test_the_release_judge_counts_neither_record_for_the_other(tmp_path, monkeypatch):
    """The lab's complete security suite passes the release judge. A real PC's shorter series of attacks passed too, every test of it, and is still no complete suite. A part of the lab's suite is none either, whatever it
    passed; the whole one is, and its page says VIRTUAL and nothing else."""
    monkeypatch.syspath_prepend(str(REPO / "tests/system"))
    from securitysuite import report
    rj = load("release_judge_of_this_test", "lab/release_judge.py")
    lab = with_states(json.loads((REPO / "evidence/M6/tgos-dev-0.1.10/security-report.json").read_text()))
    pc = json.loads((REPO / "evidence/physical/security-2026-12-11/summary.json").read_text())
    assert rj.judge_suite(lab).ok and lab["hardware"] == "VIRTUAL"
    assert pc["failed"] == 0 and pc["passed"] > 5
    judged = rj.judge_suite(pc)
    assert not judged.ok and "complete suite" in [name for ok, name, _ in judged.rows if not ok]

    def put_together(tests) -> dict:
        (tmp_path / "results").mkdir(exist_ok=True)
        for t in tests:
            (tmp_path / "results" / f"{t['id'].replace('/', '_')}.json").write_text(json.dumps(t))
        return report.build(tmp_path, {})
    part = put_together(lab["tests"][:20])
    assert part["hardware"] == "VIRTUAL" and part["summary"]["total"] == 20 and not rj.judge_suite(part).ok
    whole = put_together(lab["tests"])
    assert whole["summary"]["total"] == len(lab["tests"]) and rj.judge_suite(whole).ok
    page = (tmp_path / "security-report.md").read_text()
    assert "VIRTUAL HARDWARE." in page and "do not establish physical platform trust" in page and "PHYSICAL" not in page


@pytest.mark.parametrize("answer, verdict, reason", [("kvm", "met", "this is a virtual machine"), ("", "met", "this is a virtual machine"), ("none", "met_on_virtual_tpm", "this PC is met_on_virtual_tpm")],
                         ids=["a VM", "no answer", "a VM that systemd does not notice"])
def test_the_series_for_a_real_pc_does_not_start_in_a_vm(monkeypatch, capsys, tmp_path, answer, verdict, reason):
    """lab/suite/physical.py. A VM is refused by systemd's answer, and one that systemd does not notice by its TPM: only `met` is a real PC. No record is written then, so none can say PHYSICAL. On a real PC the tests
    begin."""
    monkeypatch.syspath_prepend(str(REPO / "lab/suite"))
    physical = load("physical_of_this_test", "lab/suite/physical.py")
    began = []

    def program(answer: str, verdict: str, out: Path) -> str:
        monkeypatch.setattr(os, "geteuid", lambda: 0)
        monkeypatch.setenv("SUDO_USER", "somebody")
        monkeypatch.setattr(sys, "argv", ["physical.py", "--out", str(out)])
        monkeypatch.setattr(physical, "sh", lambda *a, **k: subprocess.CompletedProcess(a, 0, f"{answer}\n" if answer else "", ""))
        monkeypatch.setattr(physical.grp, "getgrnam", lambda n: None)
        monkeypatch.setattr(physical, "running", lambda *_: [])
        monkeypatch.setattr(physical.os, "umask", lambda *_: 0)
        monkeypatch.setattr(physical.os, "chown", lambda *_: None)
        monkeypatch.setattr(physical, "Pc", lambda o: SimpleNamespace(out=o, raw=o / "raw", user=SimpleNamespace(pw_uid=0, pw_gid=0), status=lambda: {}, own_state=lambda: began.append(out) or sys.exit("begun")))
        monkeypatch.setattr(physical, "view", lambda _s: {"verdict": verdict})
        monkeypatch.setattr(physical, "pc_state", dict)
        with pytest.raises(SystemExit) as end:
            physical.main()
        return f"{end.value.code} {capsys.readouterr().err}"
    assert reason in program(answer, verdict, tmp_path / "vm") and began == []
    assert not list(tmp_path.rglob("summary.*"))
    assert "begun" in program("none", "met", tmp_path / "pc") and began == [tmp_path / "pc"]
