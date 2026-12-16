"""E-284: the release run reads each release image's .ostree.cfs digest for K-11 (D-115) on its lab VMs
(lab/record-deployments.sh, which runs tools/deployments.py read there), and lab/release_judge.py deployments judges
the reads: exactly one booted deployment, the release's version, the build id `release`, a well-formed digest, and one
digest per image across the reads (the fresh installation's equal to the updated VM's, E-231 step 6)."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import shutil
import struct
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


rj = _load("release_judge_e283", REPO / "lab" / "release_judge.py")
D1, D2, OLD = "a1" * 32, "b2" * 32, "cd" * 32
NEED = {"tgos": 2, "tgos-nvidia": 1}


def failed(j) -> list[str]:
    return [name for ok, name, _ in j.rows if not ok]


def dep(*, image="tgos", version="0.1.9", build="release", cfs=D1, booted=True, problem="", name="c" * 64 + ".0") -> dict:
    return {"deployment": name, "stateroot": "default", "booted": booted, "image": image, "tgos_version": version,
            "image_version": f"45.20261216-tgos.{version}", "build_id": build, "cfs_sha256": cfs, "problem": problem}


def write(d: Path, name: str, items, prefix: str = "") -> Path:
    d.mkdir(parents=True, exist_ok=True)
    p = d / name
    p.write_text(prefix + json.dumps(items, indent=2) + "\n", encoding="utf-8")
    return p


def release_reads(tmp: Path, *, install_cfs: str = D1, nvidia_cfs: str = D2) -> list[Path]:
    """What a release run of 0.1.9 leaves: the updated VM (0.1.8 kept for rollback), the installation, the NVIDIA switch."""
    m5 = tmp / "0.1.9"
    old = dep(version="0.1.8", cfs=OLD, booted=False, name="d" * 64 + ".0")
    return [write(m5, "deployments-update.json", [dep(), old]),
            write(m5 / "iso", "deployments.json", [dep(cfs=install_cfs)]),
            write(m5, "deployments-nvidia.json", [dep(image="tgos-nvidia", cfs=nvidia_cfs, name="e" * 64 + ".1"),
                                                  dep(booted=False)])]


def test_a_release_run_whose_reads_agree_passes(tmp_path):
    j = rj.judge_deployments(release_reads(tmp_path), "0.1.9", NEED)
    assert j.ok, j.report()
    report = j.report()
    assert f"cfs_sha256 {D1} (0.1.9/deployments-update.json, iso/deployments.json)" in report      # the digests step 4 adds
    assert f"cfs_sha256 {D2} (0.1.9/deployments-nvidia.json)" in report


def test_the_installation_must_give_the_updated_vms_digest(tmp_path):
    j = rj.judge_deployments(release_reads(tmp_path, install_cfs="ee" * 32), "0.1.9", NEED)
    assert failed(j) == ["tgos: one .ostree.cfs digest in 2 or more reads"]
    assert D1 in j.report() and "ee" * 32 in j.report()


def test_one_digest_per_image_even_without_a_need(tmp_path):
    a = write(tmp_path / "a", "r.json", [dep()])
    b = write(tmp_path / "b", "r.json", [dep(cfs=D2)])
    assert failed(rj.judge_deployments([a, b], "0.1.9", {})) == ["tgos: one .ostree.cfs digest in 1 or more reads"]


@pytest.mark.parametrize("change", [
    {"build_id": "dev-20261216"},                       # a developer build of the same version
    {"build_id": None},
    {"tgos_version": "0.1.8"},                          # the update did not take
    {"image": None},                                    # no image-info.json
    {"image": "bazzite"},
    {"cfs_sha256": None, "problem": "no .ostree.cfs (ostree wrote no composefs image for it)"},
    {"cfs_sha256": "A1" * 32},
    {"cfs_sha256": "a1" * 31},
    {"cfs_sha256": 7},
    {"problem": "not a composefs image (no EROFS superblock)"},
])
def test_the_booted_deployment_must_be_the_release(tmp_path, change):
    d = dep()
    d.update(change)
    j = rj.judge_deployments([write(tmp_path, "r.json", [d])], "0.1.9", {"tgos": 1})
    assert not j.ok
    assert failed(j)[0].endswith(" 0.1.9, build id release, digest read")


@pytest.mark.parametrize("items", [
    [],
    [dep(booted=False)],
    [dep(), dep(name="f" * 64 + ".1")],
    [dep(booted="true")],                               # only the JSON value true counts
])
def test_exactly_one_booted_deployment(tmp_path, items):
    j = rj.judge_deployments([write(tmp_path, "r.json", items)], "0.1.9", {})
    assert not j.ok
    assert any(name.endswith("one booted deployment") for name in failed(j))


def test_a_missing_or_unusable_read_never_passes(tmp_path):
    reads = release_reads(tmp_path)
    reads[1].unlink()
    j = rj.judge_deployments(reads, "0.1.9", NEED)
    assert failed(j) == ["iso/deployments.json: read", "tgos: one .ostree.cfs digest in 2 or more reads"]
    for body in ("", "sudo: a password is required\n", '{"not": "a list"}\n', "[1, 2]\n", "[\n  {\"booted\": true\n"):
        p = tmp_path / "bad.json"
        p.write_text(body, encoding="utf-8")
        assert not rj.judge_deployments([p], "0.1.9", {}).ok, body


def test_need_counts_the_reads_of_each_image(tmp_path):
    update, install, nvidia = release_reads(tmp_path)
    assert failed(rj.judge_deployments([update, nvidia], "0.1.9", NEED)) == ["tgos: one .ostree.cfs digest in 2 or more reads"]
    assert failed(rj.judge_deployments([update, install], "0.1.9", NEED)) == [
        "tgos-nvidia: one .ostree.cfs digest in 1 or more reads"]


def test_lines_before_the_json_are_ignored_even_with_a_bracket(tmp_path):
    banner = "Warning: Permanently added '[127.0.0.1]:2222' (ED25519) to the list of known hosts.\n"
    assert rj.judge_deployments([write(tmp_path, "r.json", [dep()], prefix=banner)], "0.1.9", {}).ok


def test_the_judges_images_are_the_tools():
    tool = _load("deployments_tool_e283", REPO / "tools" / "deployments.py")
    assert set(rj.DEPLOYMENT_IMAGES) == set(tool.IMAGES.values())


def test_command_line(tmp_path, capsys):
    reads = [str(p) for p in release_reads(tmp_path)]
    assert rj.main(["deployments", "--to", "0.1.9", "--need", "tgos=2", "--need", "tgos-nvidia=1", *reads]) == 0
    assert "RESULT: PASS (5/5 facts)" in capsys.readouterr().out
    assert rj.main(["deployments", "--to", "0.1.10", *reads]) == 1
    assert rj.main(["deployments", "--to", "0.1.9", str(tmp_path / "nope.json")]) == 1
    assert "RESULT: FAIL" in capsys.readouterr().out
    for bad in ("tgos", "tgos=0", "bazzite=1", "tgos=x", "=2"):
        with pytest.raises(SystemExit):
            rj.main(["deployments", "--to", "0.1.9", "--need", bad, reads[0]])


# --- the tool's own output, and the lab script that runs it ----------------------------------------------------------

def cfs_image(body: bytes = b"files") -> bytes:
    """libcomposefs's header at 0 and EROFS's superblock at 1024, as tools/deployments.py checks them."""
    head = struct.pack("<IIII", 0xD078629A, 1, 0, 2) + bytes(16)
    return head + bytes(1024 - len(head)) + struct.pack("<I", 0xE0F5E1E2) + bytes(124) + body


def deploy(sysroot: Path, commit: str, serial: int, cfs: bytes, *, version: str = "0.1.9") -> Path:
    d = sysroot / "ostree" / "deploy" / "default" / "deploy" / f"{commit}.{serial}"
    (d / "usr/share/tgos").mkdir(parents=True)
    (d / "usr/share/tgos/image-info.json").write_text(json.dumps(
        {"name": "TGOS", "tgos_version": version, "image_version": f"45.20261216-tgos.{version}", "build_id": "release",
         "variant": "desktop"}))
    (d / ".ostree.cfs").write_bytes(cfs)
    return d


def test_the_tools_read_of_a_booted_system_passes_the_judge(tmp_path, monkeypatch, capsys):
    tool = _load("deployments_tool_e283b", REPO / "tools" / "deployments.py")
    sysroot = tmp_path / "sysroot"
    image = cfs_image(b"0.1.9")
    deploy(sysroot, "a" * 64, 0, image)
    deploy(sysroot, "b" * 64, 1, cfs_image(b"0.1.8"), version="0.1.8")
    link = sysroot / "ostree" / "boot.1" / "default" / ("9" * 64) / "0"            # as ostree lays out its boot links
    link.parent.mkdir(parents=True)
    link.symlink_to(Path("../../../deploy/default/deploy") / ("a" * 64 + ".0"))
    cmdline = tmp_path / "cmdline"
    cmdline.write_text(f"BOOT_IMAGE=(hd0,gpt3)/vmlinuz ostree=/ostree/boot.1/default/{'9' * 64}/0 rw\n")
    monkeypatch.setattr(tool, "RUNNING_SYSROOT", sysroot)
    monkeypatch.setattr(tool, "PROC_CMDLINE", cmdline)
    assert tool.main(["read", "--sysroot", str(sysroot)]) == 0
    p = tmp_path / "r.json"
    p.write_text(capsys.readouterr().out)
    j = rj.judge_deployments([p], "0.1.9", {"tgos": 1})
    assert j.ok, j.report()
    assert hashlib.sha256(image).hexdigest() in j.report()


@pytest.fixture()
def fake_lab(tmp_path):
    """A copy of the lab scripts and the tool, with a vm-ssh.sh that runs the command here and a sudo that points the
    read at a sysroot of the test's own."""
    if shutil.which("bash") is None:
        pytest.skip("needs bash")
    repo = tmp_path / "repo"
    (repo / "lab").mkdir(parents=True)
    (repo / "tools").mkdir()
    for name in ("lib.sh", "record-deployments.sh"):
        shutil.copy2(REPO / "lab" / name, repo / "lab" / name)
    shutil.copy2(REPO / "tools" / "deployments.py", repo / "tools" / "deployments.py")
    ssh = repo / "lab" / "vm-ssh.sh"
    ssh.write_text('#!/usr/bin/env bash\nshift\nexec bash -c "$*"\n')
    ssh.chmod(0o755)
    bindir = tmp_path / "bin"
    bindir.mkdir()
    sudo = bindir / "sudo"
    sudo.write_text('#!/bin/sh\nexec "$@" --sysroot "$FAKE_SYSROOT"\n')
    sudo.chmod(0o755)
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    env = dict(os.environ, PATH=f"{bindir}{os.pathsep}{os.environ.get('PATH', '')}", FAKE_SYSROOT=str(tmp_path / "sysroot"),
               TMPDIR=str(scratch), LAB_ROOT=str(tmp_path / "lab-root"))

    def run(out: Path) -> subprocess.CompletedProcess:
        return subprocess.run(["bash", str(repo / "lab" / "record-deployments.sh"), "tgos-dev", str(out)], env=env,
                              capture_output=True, text=True, timeout=60)
    return run, tmp_path / "sysroot", scratch


def test_record_deployments_keeps_the_tools_json_and_exit(fake_lab, tmp_path):
    run, sysroot, scratch = fake_lab
    image = cfs_image(b"0.1.9")
    deploy(sysroot, "a" * 64, 0, image)
    out = tmp_path / "ev" / "deployments.json"
    r = run(out)
    assert r.returncode == 0, r.stderr
    found = json.loads(out.read_text())
    assert [(d["image"], d["tgos_version"], d["cfs_sha256"]) for d in found] == [
        ("tgos", "0.1.9", hashlib.sha256(image).hexdigest())]
    assert not out.with_name("deployments.json.err").exists()
    assert re.search(rf"tgos 0\.1\.9 build id release cfs_sha256 {hashlib.sha256(image).hexdigest()}$", r.stdout, re.M)
    assert list(scratch.iterdir()) == []                         # the copy of the tool is gone again

    (sysroot / "ostree/deploy/default/deploy" / ("a" * 64 + ".0") / ".ostree.cfs").write_bytes(b"not composefs")
    r = run(out)
    assert r.returncode == 1                                     # the read's own exit status comes through
    assert "not a composefs image" in json.loads(out.read_text())[0]["problem"]


def test_the_scripts_write_what_release_all_judges():
    """release-test.sh and image-install-test.sh write the reads; release-all.sh judges those three paths."""
    test = (REPO / "lab" / "release-test.sh").read_text(encoding="utf-8")
    install = (REPO / "lab" / "image-install-test.sh").read_text(encoding="utf-8")
    everything = (REPO / "lab" / "release-all.sh").read_text(encoding="utf-8")
    assert 'OUT="$REPO/evidence/M5/$VER"' in test
    for name in ("deployments-update.json", "deployments-nvidia.json"):
        assert f'record-deployments.sh" "$VM" "$OUT/{name}"' in test
        assert f'deployments --to "$VER" "$OUT/{name}"' in test
    assert 'record-deployments.sh" "$VM" "$EV/deployments.json"' in install
    assert 'EV="$REPO/evidence/M5/$VER/iso" "$L/image-install-test.sh"' in everything
    assert 'M5="$REPO/evidence/M5/$VER"' in everything
    assert re.search(r'release_judge\.py" deployments --to "\$VER" --need tgos=2 --need tgos-nvidia=1 \\\n\s+'
                     r'"\$M5/deployments-update\.json" "\$M5/iso/deployments\.json" "\$M5/deployments-nvidia\.json" '
                     r'\| tee "\$M5/deployments\.txt"', everything)
    # the NVIDIA read comes before the VM goes back to the snapshot at the end of release-test.sh
    assert test.index('"$OUT/deployments-nvidia.json"') < test.rindex('vm-snapshot.sh" "$VM" revert "$SNAP"')


def test_a_read_nested_too_deeply_fails_cleanly(tmp_path):
    p = tmp_path / "r.json"
    p.write_text("[" * 100000 + "]" * 100000)
    j = rj.judge_deployments([p], "0.1.9", {})
    assert failed(j)[0].endswith(": read") and "RESULT: FAIL" in j.report()


@pytest.mark.parametrize("good", [True, False])
def test_release_all_stops_when_the_reads_fail(tmp_path, good):
    """Runs release-all.sh's own lines for the judgement under lab/lib.sh's shell options: a failed judgement must end
    the run before step 5 (review of E-284)."""
    if shutil.which("bash") is None:
        pytest.skip("needs bash")
    script = (REPO / "lab" / "release-all.sh").read_text(encoding="utf-8")
    m = re.search(r'^M5="\$REPO/evidence/M5/\$VER"\n.*?\| tee "\$M5/deployments\.txt"\n', script, re.M | re.S)
    assert m, "release-all.sh's judgement lines moved"
    root = tmp_path / "root"
    release_reads(root / "evidence" / "M5", install_cfs=D1 if good else "ee" * 32)
    shell = (f'source "{REPO}/lab/lib.sh"\nREPO="{root}"; L="{REPO}/lab"; VER=0.1.9\n' + m.group(0) + 'echo "step 5 reached"\n')
    r = subprocess.run(["bash", "-c", shell], capture_output=True, text=True, timeout=60)
    assert ("step 5 reached" in r.stdout) is good and (r.returncode == 0) is good, (r.returncode, r.stdout, r.stderr)
    assert (root / "evidence/M5/0.1.9/deployments.txt").read_text().rstrip().endswith(
        "RESULT: PASS (5/5 facts)" if good else "RESULT: FAIL (4/5 facts)")
