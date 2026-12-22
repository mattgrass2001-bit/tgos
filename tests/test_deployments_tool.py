"""tools/deployments.py: the release step that lists a published deployment for K-11 (D-115, D-121, E-259).

A release cannot list its own deployment (the list is inside the digest), so after a release run the lab reads the
SHA-256 of the deployment's .ostree.cfs and adds it to data/reference/deployments.json. These tests build ostree
sysroots in a temporary directory: a deployment directory `<commit>.<serial>` with `.ostree.cfs` (composefs header at 0,
EROFS superblock at 1024) and usr/share/tgos/image-info.json as branding.py and update-source.py write it.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import struct
from pathlib import Path

import pytest

from tgos.eventlog.systemd_log import Pcr11Log, Pcr11Record
from tgos.policy import deployment as dp

ROOT = Path(__file__).resolve().parents[1]
COMMIT_A, COMMIT_B = "a" * 64, "b" * 64


@pytest.fixture()
def tool():
    spec = importlib.util.spec_from_file_location("deployments_tool_e259", ROOT / "tools/deployments.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def cfs_image(body: bytes = b"files") -> bytes:
    head = struct.pack("<IIII", 0xD078629A, 1, 0, 2) + bytes(16)
    return head + bytes(1024 - len(head)) + struct.pack("<I", 0xE0F5E1E2) + bytes(124) + body


def deploy(sysroot: Path, commit: str = COMMIT_A, serial: int = 0, *, variant: str = "desktop",
           version: str = "0.1.9", build_id: str = "release", cfs: bytes | None = None, stateroot: str = "default") -> Path:
    d = sysroot / "ostree" / "deploy" / stateroot / "deploy" / f"{commit}.{serial}"
    (d / "usr/share/tgos").mkdir(parents=True)
    info = {"name": "TGOS", "tgos_version": version, "image_version": f"42.20261216-tgos.{version}", "build_id": build_id,
            "variant": variant}
    (d / "usr/share/tgos/image-info.json").write_text(json.dumps(info))
    (d / ".ostree.cfs").write_bytes(cfs_image() if cfs is None else cfs)
    (d.parent / f"{commit}.{serial}.origin").write_text("[origin]\n")
    return d


@pytest.fixture()
def listfile(tmp_path) -> Path:
    p = tmp_path / "deployments.json"
    published = json.loads((ROOT / "data/reference/deployments.json").read_text())
    published["entries"] = []            # the tests start from an empty list, whatever has been published since (0.1.9: E-286)
    p.write_text(json.dumps(published, indent=2) + "\n")
    return p


def run(tool, listfile, *argv) -> int:
    return tool.main(["--file", str(listfile), *argv])


def entries(listfile) -> list[dict]:
    return json.loads(listfile.read_text())["entries"]


def pcr11_for(words: list[str]) -> tuple[bytes, Pcr11Log]:
    value, records = bytes(32), []
    for w in words:
        d = hashlib.sha256(w.encode()).digest()
        value = hashlib.sha256(value + d).digest()
        records.append(Pcr11Record(d.hex(), w))
    return value, Pcr11Log(tuple(records))


# --- read ----------------------------------------------------------------------------------------------------------------

def test_read_names_every_deployment_with_its_image_version_and_digest(tool, tmp_path, capsys):
    deploy(tmp_path, COMMIT_A, 0)
    deploy(tmp_path, COMMIT_B, 1, variant="nvidia-open", version="0.1.8", build_id="dev-g1234567", cfs=cfs_image(b"other"))
    (tmp_path / "ostree/deploy/default/deploy/not-a-deployment").mkdir()
    assert tool.main(["read", "--sysroot", str(tmp_path)]) == 0
    found = json.loads(capsys.readouterr().out)
    assert [(d["deployment"], d["image"], d["tgos_version"], d["build_id"]) for d in found] == [
        (f"{COMMIT_A}.0", "tgos", "0.1.9", "release"), (f"{COMMIT_B}.1", "tgos-nvidia", "0.1.8", "dev-g1234567")]
    assert found[0]["cfs_sha256"] == hashlib.sha256(cfs_image()).hexdigest()
    assert found[1]["cfs_sha256"] == hashlib.sha256(cfs_image(b"other")).hexdigest()


def test_read_reports_a_deployment_without_a_composefs_image(tool, tmp_path, capsys):
    d = deploy(tmp_path)
    (d / ".ostree.cfs").unlink()
    assert tool.main(["read", "--sysroot", str(tmp_path)]) == 1
    assert "no .ostree.cfs" in json.loads(capsys.readouterr().out)[0]["problem"]


def test_read_of_a_system_without_deployments_fails(tool, tmp_path):
    assert tool.main(["read", "--sysroot", str(tmp_path)]) == 1


# --- add from a sysroot --------------------------------------------------------------------------------------------------

def test_add_lists_the_release_deployment_and_k11_then_names_it(tool, tmp_path, listfile):
    deploy(tmp_path)
    digest = hashlib.sha256(cfs_image()).hexdigest()
    assert run(tool, listfile, "add", "--image", "tgos", "--release", "0.1.9", "--sysroot", str(tmp_path)) == 0
    assert entries(listfile) == [{"image": "tgos", "cfs_sha256": digest, "releases": ["0.1.9"], "withdrawn": ""}]
    pcr11, log = pcr11_for(["enter-initrd", f"tgos-deployment:composefs-verity:cfs-sha256:{digest}", "leave-initrd",
                            "sysinit", "ready"])
    f = dp.judge(pcr11, log, dp.DeploymentList.load(listfile))
    assert f.ok and f.entry.releases == ("0.1.9",), f.problems
    assert run(tool, listfile, "verify") == 0


def test_a_second_release_with_the_same_deployment_is_added_to_its_entry(tool, tmp_path, listfile):
    deploy(tmp_path)
    assert run(tool, listfile, "add", "--image", "tgos", "--release", "0.1.9", "--sysroot", str(tmp_path)) == 0
    other = tmp_path / "second"
    deploy(other, version="0.1.10")
    assert run(tool, listfile, "add", "--image", "tgos", "--release", "0.1.10", "--sysroot", str(other)) == 0
    assert [e["releases"] for e in entries(listfile)] == [["0.1.9", "0.1.10"]]


@pytest.mark.parametrize("argv, why", [
    (["--image", "tgos-nvidia", "--release", "0.1.9"], "is image tgos, not tgos-nvidia"),
    (["--image", "tgos", "--release", "0.1.10"], "is TGOS '0.1.9', not 0.1.10"),
    (["--image", "tgos", "--release", "0.1.9-dev"], "a release is named like 0.1.9"),
    (["--image", "tgos", "--release", "0.1.9", "--deployment", f"{COMMIT_B}.0"], "no deployment named"),
])
def test_add_refuses_a_deployment_that_is_not_the_named_release(tool, tmp_path, listfile, capsys, argv, why):
    deploy(tmp_path)
    before = listfile.read_bytes()
    assert run(tool, listfile, "add", *argv, "--sysroot", str(tmp_path)) == 1
    assert why in capsys.readouterr().err
    assert listfile.read_bytes() == before


@pytest.mark.parametrize("build_id", ["dev-g1234567", "dev-20261216", "lab-test1", "Release", "release ", "", None])
def test_add_refuses_a_developer_build(tool, tmp_path, listfile, capsys, build_id):
    d = deploy(tmp_path, build_id=build_id or "")
    if build_id is None:
        info = json.loads((d / "usr/share/tgos/image-info.json").read_text())
        del info["build_id"]
        (d / "usr/share/tgos/image-info.json").write_text(json.dumps(info))
    assert run(tool, listfile, "add", "--image", "tgos", "--release", "0.1.9", "--sysroot", str(tmp_path)) == 1
    assert "not a release build" in capsys.readouterr().err
    assert entries(listfile) == []


def test_add_refuses_a_deployment_whose_image_information_is_a_link(tool, tmp_path, listfile, capsys):
    d = deploy(tmp_path)
    real = tmp_path / "elsewhere.json"
    (d / "usr/share/tgos/image-info.json").rename(real)
    (d / "usr/share/tgos/image-info.json").symlink_to(real)
    assert run(tool, listfile, "add", "--image", "tgos", "--release", "0.1.9", "--sysroot", str(tmp_path)) == 1
    assert "is image (unknown)" in capsys.readouterr().err
    assert entries(listfile) == []


def test_add_needs_a_deployment_named_when_two_are_installed(tool, tmp_path, listfile, capsys):
    deploy(tmp_path, COMMIT_A, 0)
    deploy(tmp_path, COMMIT_B, 0, cfs=cfs_image(b"other"))
    assert run(tool, listfile, "add", "--image", "tgos", "--release", "0.1.9", "--sysroot", str(tmp_path)) == 1
    assert "2 deployments match" in capsys.readouterr().err
    assert run(tool, listfile, "add", "--image", "tgos", "--release", "0.1.9", "--sysroot", str(tmp_path),
               "--deployment", f"{COMMIT_B}.0") == 0
    assert [e["cfs_sha256"] for e in entries(listfile)] == [hashlib.sha256(cfs_image(b"other")).hexdigest()]


@pytest.mark.parametrize("kind, why", [
    ("link", "Too many levels of symbolic links"), ("directory", "not a regular file"), ("fifo", "not a regular file"),
    ("no composefs header", "no composefs header"), ("no EROFS superblock", "no EROFS superblock"),
    ("empty", "no composefs header")])
def test_add_refuses_a_file_that_is_not_a_composefs_image(tool, tmp_path, listfile, capsys, kind, why):
    d = deploy(tmp_path)
    cfs = d / ".ostree.cfs"
    cfs.unlink()
    if kind == "link":
        (tmp_path / "real.cfs").write_bytes(cfs_image())
        cfs.symlink_to(tmp_path / "real.cfs")
    elif kind == "directory":
        cfs.mkdir()
    elif kind == "fifo":
        os.mkfifo(cfs)                  # opened without blocking, then refused
    elif kind == "no composefs header":
        cfs.write_bytes(bytes(4) + cfs_image()[4:])
    elif kind == "no EROFS superblock":
        img = bytearray(cfs_image())
        img[1024:1028] = bytes(4)
        cfs.write_bytes(bytes(img))
    else:
        cfs.write_bytes(b"")
    assert run(tool, listfile, "add", "--image", "tgos", "--release", "0.1.9", "--sysroot", str(tmp_path)) == 1
    assert entries(listfile) == []
    err = capsys.readouterr().err
    assert "tools/deployments.py: ValueError" in err and why in err


# --- add a digest read elsewhere -----------------------------------------------------------------------------------------

def test_add_takes_a_digest_read_elsewhere(tool, listfile):
    assert run(tool, listfile, "add", "--image", "tgos-nvidia", "--release", "0.1.9", "--cfs-sha256", "c" * 64) == 0
    assert entries(listfile) == [{"image": "tgos-nvidia", "cfs_sha256": "c" * 64, "releases": ["0.1.9"], "withdrawn": ""}]


@pytest.mark.parametrize("digest", ["C" * 64, "c" * 63, "c" * 65, "sha256:" + "c" * 64, ""])
def test_add_refuses_a_digest_that_is_not_lower_case_hex(tool, listfile, capsys, digest):
    assert run(tool, listfile, "add", "--image", "tgos", "--release", "0.1.9", "--cfs-sha256", digest) == 1
    assert "--cfs-sha256: not 64 lower-case hex digits" in capsys.readouterr().err
    assert entries(listfile) == []


def test_add_refuses_a_digest_listed_for_the_other_image(tool, listfile, capsys):
    assert run(tool, listfile, "add", "--image", "tgos", "--release", "0.1.9", "--cfs-sha256", "c" * 64) == 0
    before = listfile.read_bytes()
    assert run(tool, listfile, "add", "--image", "tgos-nvidia", "--release", "0.1.9", "--cfs-sha256", "c" * 64) == 1
    assert "is listed for image 'tgos', not tgos-nvidia" in capsys.readouterr().err
    assert listfile.read_bytes() == before


def test_add_refuses_to_name_a_release_in_a_withdrawn_entry(tool, listfile, capsys):
    data = json.loads(listfile.read_text())
    data["entries"] = [{"image": "tgos", "cfs_sha256": "c" * 64, "releases": ["0.1.9"], "withdrawn": "unsafe"}]
    listfile.write_text(json.dumps(data))
    before = listfile.read_bytes()
    assert run(tool, listfile, "add", "--image", "tgos", "--release", "0.1.10", "--cfs-sha256", "c" * 64) == 1
    assert "is withdrawn ('unsafe'): K-11 refuses it for every release" in capsys.readouterr().err
    assert listfile.read_bytes() == before


def test_a_release_listed_already_is_not_added_twice(tool, listfile, capsys):
    assert run(tool, listfile, "add", "--image", "tgos", "--release", "0.1.9", "--cfs-sha256", "c" * 64) == 0
    before = listfile.read_bytes()
    assert run(tool, listfile, "add", "--image", "tgos", "--release", "0.1.9", "--cfs-sha256", "c" * 64) == 0
    assert "listed already for release 0.1.9" in capsys.readouterr().out
    assert listfile.read_bytes() == before


def test_deployment_needs_sysroot(tool, listfile):
    with pytest.raises(SystemExit) as e:
        run(tool, listfile, "add", "--image", "tgos", "--release", "0.1.9", "--cfs-sha256", "c" * 64,
            "--deployment", f"{COMMIT_A}.0")
    assert e.value.code == 2


def test_add_to_a_file_that_is_not_a_list_changes_nothing(tool, tmp_path):
    bad = tmp_path / "deployments.json"
    bad.write_text('{"format": "something-else", "entries": []}')
    assert tool.main(["--file", str(bad), "add", "--image", "tgos", "--release", "0.1.9", "--cfs-sha256", "c" * 64]) == 1
    assert bad.read_text() == '{"format": "something-else", "entries": []}'


# --- verify --------------------------------------------------------------------------------------------------------------

def test_the_published_list_verifies(tool):
    assert tool.main(["verify"]) == 0


@pytest.mark.parametrize("entries_, why", [
    ([{"image": "tgos", "cfs_sha256": "c" * 64}, {"image": "tgos", "cfs_sha256": "c" * 64, "releases": ["0.1.9"]}],
     "is listed 2 times"),
    ([{"image": "bazzite", "cfs_sha256": "c" * 64}], "is not a TGOS image"),
    ([{"image": "tgos", "cfs_sha256": "C" * 64}], "not 64 lower-case hex digits"),
])
def test_verify_finds_a_bad_list(tool, listfile, capsys, entries_, why):
    data = json.loads(listfile.read_text())
    data["entries"] = entries_
    listfile.write_text(json.dumps(data))
    assert run(tool, listfile, "verify") == 1
    assert why in capsys.readouterr().err


@pytest.mark.parametrize("content", [None, "not json", '{"format": "tgos-deployments/2", "entries": []}'])
def test_verify_fails_on_a_missing_or_unreadable_list(tool, tmp_path, content):
    p = tmp_path / "deployments.json"
    if content is not None:
        p.write_text(content)
    assert tool.main(["--file", str(p), "verify"]) == 1


def test_add_to_a_list_with_a_bad_entry_changes_nothing(tool, listfile, capsys):
    data = json.loads(listfile.read_text())
    data["entries"] = [{"image": "bazzite", "cfs_sha256": "d" * 64}]
    listfile.write_text(json.dumps(data))
    before = listfile.read_bytes()
    assert run(tool, listfile, "add", "--image", "tgos", "--release", "0.1.9", "--cfs-sha256", "c" * 64) == 1
    assert "not changed" in capsys.readouterr().err
    assert listfile.read_bytes() == before and not listfile.with_name("deployments.json.new").exists()


def test_read_marks_the_deployment_the_running_system_booted(tool, tmp_path, monkeypatch, capsys):
    deploy(tmp_path, COMMIT_A, 0)
    deploy(tmp_path, COMMIT_B, 0, cfs=cfs_image(b"other"))
    boot = tmp_path / "ostree/boot.1/default/" / ("e" * 64)
    boot.mkdir(parents=True)
    (boot / "0").symlink_to(f"../../../deploy/default/deploy/{COMMIT_B}.0")
    cmdline = tmp_path / "cmdline"
    cmdline.write_text(f"BOOT_IMAGE=(hd0,gpt2)/vmlinuz ostree=/ostree/boot.1/default/{'e' * 64}/0 rw\n")
    monkeypatch.setattr(tool, "PROC_CMDLINE", cmdline)
    monkeypatch.setattr(tool, "RUNNING_SYSROOT", tmp_path)
    assert tool.main(["read", "--sysroot", str(tmp_path)]) == 0
    assert [d["booted"] for d in json.loads(capsys.readouterr().out)] == [False, True]
    other = tmp_path / "mounted-disk"          # another system's sysroot: the running kernel's ostree= says nothing of it
    deploy(other, COMMIT_B, 0)
    (other / "ostree/boot.1/default").mkdir(parents=True)
    boot.rename(other / "ostree/boot.1/default" / boot.name)
    assert tool.main(["read", "--sysroot", str(other)]) == 0
    assert [d["booted"] for d in json.loads(capsys.readouterr().out)] == [False]


@pytest.mark.parametrize("line", ["rw quiet", "ostree=/ostree/boot.1/default/x/0 ostree=/ostree/boot.1/default/x/0",
                                  "ostree=/ostree/deploy/default/deploy/not-a-deployment"])
def test_read_marks_nothing_booted_without_one_ostree_argument_to_a_deployment(tool, tmp_path, monkeypatch, capsys, line):
    deploy(tmp_path)
    (tmp_path / "ostree/deploy/default/deploy/not-a-deployment").mkdir()
    (tmp_path / "ostree/boot.1/default/x").mkdir(parents=True)
    (tmp_path / "ostree/boot.1/default/x/0").symlink_to(f"../../../deploy/default/deploy/{COMMIT_A}.0")
    cmdline = tmp_path / "cmdline"
    cmdline.write_text(line + "\n")
    monkeypatch.setattr(tool, "PROC_CMDLINE", cmdline)
    monkeypatch.setattr(tool, "RUNNING_SYSROOT", tmp_path)
    tool.main(["read", "--sysroot", str(tmp_path)])
    assert not any(d["booted"] for d in json.loads(capsys.readouterr().out))



# --- review RD-1..RD-9 (E-259) ------------------------------------------------------------------------------------------

def test_the_tools_own_names_match_the_package(tool):
    from tgos.policy import bootfiles, deployment
    assert tool.IMAGES == bootfiles.IMAGES and tool.DEFAULT_LIST == deployment.DEFAULT_LIST


def test_read_survives_deeply_nested_image_information(tool, tmp_path, capsys):          # RD-2
    d = deploy(tmp_path)
    (d / "usr/share/tgos/image-info.json").write_text("[" * 30000)
    deploy(tmp_path, COMMIT_B, 0, cfs=cfs_image(b"other"))
    assert tool.main(["read", "--sysroot", str(tmp_path)]) == 0
    found = json.loads(capsys.readouterr().out)
    assert [d["image"] for d in found] == [None, "tgos"]


@pytest.mark.parametrize("linked", ["usr/share/tgos", "usr", "usr/share/tgos/image-info.json"])
def test_add_reads_no_image_information_through_a_link(tool, tmp_path, listfile, capsys, linked):   # RD-3
    d = deploy(tmp_path)
    outside = tmp_path / "outside"
    (d / linked).rename(outside)
    (d / linked).symlink_to(outside)
    assert run(tool, listfile, "add", "--image", "tgos", "--release", "0.1.9", "--sysroot", str(tmp_path)) == 1
    assert "is image (unknown)" in capsys.readouterr().err
    assert entries(listfile) == []


@pytest.mark.parametrize("linked", ["ostree/deploy/default", "ostree/deploy/default/deploy", "ostree"])
def test_a_deployment_reached_through_a_link_is_not_read(tool, tmp_path, listfile, linked):     # RD-3
    sysroot = tmp_path / "sysroot"
    deploy(sysroot)
    outside = tmp_path / "outside"
    (sysroot / linked).rename(outside)
    (sysroot / linked).symlink_to(outside)
    assert tool.main(["read", "--sysroot", str(sysroot)]) == 1
    assert run(tool, listfile, "add", "--image", "tgos", "--release", "0.1.9", "--sysroot", str(sysroot)) == 1
    assert entries(listfile) == []


@pytest.mark.parametrize("field", ["tgos_version", "build_id"])
def test_untrusted_text_reaches_the_terminal_escaped_and_short(tool, tmp_path, listfile, capsys, field):   # RD-4
    d = deploy(tmp_path)
    info = json.loads((d / "usr/share/tgos/image-info.json").read_text())
    info[field] = "\x1b[2J" + "x" * 5000
    (d / "usr/share/tgos/image-info.json").write_text(json.dumps(info))
    assert run(tool, listfile, "add", "--image", "tgos", "--release", "0.1.9", "--sysroot", str(tmp_path)) == 1
    err = capsys.readouterr().err
    assert "\x1b" not in err and "\\x1b[2J" in err and len(err) < 400


def test_an_entry_whose_releases_are_not_a_list_refuses_add(tool, listfile, capsys):       # RD-5
    data = json.loads(listfile.read_text())
    data["entries"] = [{"image": "tgos", "cfs_sha256": "c" * 64, "releases": None}]
    listfile.write_text(json.dumps(data))
    before = listfile.read_bytes()
    assert run(tool, listfile, "add", "--image", "tgos", "--release", "0.1.9", "--cfs-sha256", "c" * 64) == 1
    assert "'releases' is not a list" in capsys.readouterr().err
    assert listfile.read_bytes() == before


def test_a_lone_copy_reads_without_importing_anything_beside_it(tmp_path):               # RD-6
    import subprocess
    import sys
    copy = tmp_path / "x" / "deployments.py"
    copy.parent.mkdir()
    copy.write_text((ROOT / "tools/deployments.py").read_text())
    planted = tmp_path / "src" / "tgos"
    planted.mkdir(parents=True)
    marker = tmp_path / "planted-ran"
    (planted / "__init__.py").write_text(f"open({str(marker)!r}, 'w').close()\n")
    sysroot = tmp_path / "sysroot"
    deploy(sysroot)
    r = subprocess.run([sys.executable, "-I", str(copy), "read", "--sysroot", str(sysroot)], capture_output=True,
                       text=True, cwd=tmp_path, env={"PATH": "/usr/bin:/bin"})
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout)[0]["cfs_sha256"] == hashlib.sha256(cfs_image()).hexdigest()
    assert not marker.exists()


def test_the_booted_deployment_is_told_apart_from_its_namesake_in_another_stateroot(tool, tmp_path, monkeypatch,
                                                                                       capsys):     # RD-9
    deploy(tmp_path, COMMIT_A, 0, stateroot="default")
    deploy(tmp_path, COMMIT_A, 0, stateroot="other")
    boot = tmp_path / "ostree/boot.1/other" / ("e" * 64)
    boot.mkdir(parents=True)
    (boot / "0").symlink_to(f"../../../deploy/other/deploy/{COMMIT_A}.0")
    cmdline = tmp_path / "cmdline"
    cmdline.write_text(f"ostree=/ostree/boot.1/other/{'e' * 64}/0\n")
    monkeypatch.setattr(tool, "PROC_CMDLINE", cmdline)
    monkeypatch.setattr(tool, "RUNNING_SYSROOT", tmp_path)
    tool.main(["read", "--sysroot", str(tmp_path)])
    assert [(d["stateroot"], d["booted"]) for d in json.loads(capsys.readouterr().out)] == [
        ("default", False), ("other", True)]


def test_a_failed_check_leaves_no_staged_file(tool, listfile, monkeypatch):                # RD-9
    def broken(*a, **k):
        raise OSError("disk full")
    monkeypatch.setattr(tool, "_verify", broken)
    before = listfile.read_bytes()
    assert run(tool, listfile, "add", "--image", "tgos", "--release", "0.1.9", "--cfs-sha256", "c" * 64) == 1
    assert listfile.read_bytes() == before and not listfile.with_name("deployments.json.new").exists()


def test_a_copy_in_a_directory_anyone_may_write_imports_nothing_from_it(tmp_path):         # RD-6
    import subprocess
    import sys
    shared = tmp_path / "shared"
    (shared / "x").mkdir(parents=True)
    shared.chmod(0o1777)
    (shared / "x" / "deployments.py").write_text((ROOT / "tools/deployments.py").read_text())
    (shared / "src" / "tgos").mkdir(parents=True)
    marker = tmp_path / "planted-ran"
    (shared / "src" / "tgos" / "__init__.py").write_text(f"open({str(marker)!r}, 'w').close()\n")
    for argv in (["verify"], ["add", "--image", "tgos", "--release", "0.1.9", "--cfs-sha256", "c" * 64]):
        r = subprocess.run([sys.executable, "-I", str(shared / "x" / "deployments.py"), *argv], capture_output=True,
                           text=True, cwd=tmp_path, env={"PATH": "/usr/bin:/bin"})
        assert r.returncode == 1 and "anyone may write it" in r.stderr, r.stderr
    assert not marker.exists()
