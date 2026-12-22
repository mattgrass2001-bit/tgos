"""tgos.bootentries: General (developer) mode GRUB entries derived from ostree BLS entries (D-003)."""
from __future__ import annotations

import base64
import contextlib
import errno
import json
import os
import re
import shlex
import stat
import subprocess
import threading
import time
from pathlib import Path

import pytest

from tgos import bootentries as be
from tgos.policy import cmdline as kcmd

LSM = "lockdown,yama,integrity,selinux,bpf,landlock,ipe"
PROTECTED = [
    "lockdown=integrity", "module.sig_enforce=1", "sysctl.kernel.kexec_load_disabled=1", "intel_iommu=on",
    "amd_iommu=force_isolation", "iommu.passthrough=0", "iommu.strict=1", "efi=disable_early_pci_dma",
    f"lsm={LSM}", "sysctl.kernel.yama.ptrace_scope=2", "sysctl.kernel.kptr_restrict=1",
    "sysctl.kernel.dmesg_restrict=1", "sysctl.kernel.unprivileged_bpf_disabled=1",
    "sysctl.kernel.perf_event_paranoid=2", "tgos.mode=protected",
]
BASE_OPTS = "rw rhgb quiet root=UUID=6f1ac0de-1111-4222-8333-944455556666 rootflags=subvol=root"
CSUM0 = "a1" * 32
CSUM1 = "b2" * 32
COMMIT0 = "c3" * 32
COMMIT1 = "d4" * 32
KEY_ID = "tgos-enroll-key"                        # the block's last entry: the way back to shim's key screen (0.1.8)
KVER0 = "7.3.5-ogc3.1.fc45.x86_64"               # the kernel of 0.1.7's base
KVER1 = "7.3.2-ogc1.1.fc45.x86_64"
KVER_018 = "7.3.6-ogc4.1.fc45.x86_64"             # the kernel of 0.1.8's base (45.20261207)
REPO = Path(__file__).resolve().parents[1]


def pem_der(name: str) -> bytes:
    """A real certificate from data/wellknown-keys as DER, the form of the image's akmods-ublue.der and of the key file."""
    text = (REPO / "data" / "wellknown-keys" / f"{name}.pem").read_text()
    return base64.b64decode("".join(line for line in text.splitlines() if line and not line.startswith("-----")))


# The certificate of the TGOS kernel's key, byte for byte the image's /etc/pki/akmods/certs/akmods-ublue.der (SHA-256 4e5c6847...,
# data/wellknown-keys/index.json), and a real certificate of somebody else.
CERT, OTHER_CERT = pem_der("universal-blue-ksign-20240711"), pem_der("fedora-secure-boot-ca-20200709")


def put_cert(root: Path, data: bytes, rel: str = "usr/etc") -> Path:
    f = root / rel / "pki/akmods/certs/akmods-ublue.der"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(data)
    return f


def toml_for(params: list[str]) -> str:
    body = ",\n".join(f'  "{p}"' for p in params)
    return f"# test\nkargs = [\n{body}\n]\nmatch-architectures = [\"x86_64\", \"aarch64\"]\n"


def bls(title, version, csum, kver, options, stateroot="default"):
    return (f"title {title}\nversion {version}\n"
            f"options {options}\n"
            f"linux /ostree/{stateroot}-{csum}/vmlinuz-{kver}\n"
            f"initrd /ostree/{stateroot}-{csum}/initramfs-{kver}.img\n")


def add_deployment(sysroot, csum, commit, params, bootversion=1, stateroot="default", serial=0):
    """A deployment directory plus its ostree bootlink, laid out as ostree does. params=None: no TGOS kargs.d file
    (e.g. stock Bazzite); otherwise the deployment ships /usr/lib/bootc/kargs.d/10-tgos-protected.toml. Both have the
    certificate of the kernel's key in /usr/etc, as Bazzite and TGOS do."""
    dep = sysroot / "ostree" / "deploy" / stateroot / "deploy" / f"{commit}.{serial}"
    (dep / be.KARGS_DIR_REL).mkdir(parents=True, exist_ok=True)
    put_cert(dep, CERT)
    if params is not None:
        (dep / be.KARGS_DIR_REL / be.KARGS_FILE_NAME).write_text(toml_for(params))
    link = sysroot / "ostree" / f"boot.{bootversion}" / stateroot / csum
    link.mkdir(parents=True, exist_ok=True)
    os.symlink(f"../../../deploy/{stateroot}/deploy/{commit}.{serial}", link / str(serial))
    return dep


@pytest.fixture
def system(tmp_path):
    """A fake bootc system: /boot with loader -> loader.1, /sysroot with two deployments, running root /."""
    boot, sysroot, root = tmp_path / "boot", tmp_path / "sysroot", tmp_path / "root"
    (boot / "grub2").mkdir(parents=True)
    # stale entries in the inactive loader dir must be ignored
    (boot / "loader.0" / "entries").mkdir(parents=True)
    (boot / "loader.0" / "entries" / "ostree-1.conf").write_text(
        bls("Stale (ostree:0)", "1", "ff" * 32, "6.0.0", BASE_OPTS + " ostree=/ostree/boot.0/default/x/0"))
    ent = boot / "loader.1" / "entries"
    ent.mkdir(parents=True)
    os.symlink("loader.1", boot / "loader")
    opts0 = f"{BASE_OPTS} ostree=/ostree/boot.1/default/{CSUM0}/0 " + " ".join(PROTECTED)
    # rollback deployment came from an older image whose lsm list differed and had no efi= parameter
    old_protected = [p for p in PROTECTED if not p.startswith(("lsm=", "efi="))] + ["lsm=yama,integrity,selinux,bpf,landlock"]
    opts1 = f"{BASE_OPTS} ostree=/ostree/boot.1/default/{CSUM1}/0 " + " ".join(old_protected)
    (ent / "ostree-2.conf").write_text(bls("TGOS 45.20261125-tgos.0.1.0 (ostree:0)", "2", CSUM0, KVER0, opts0))
    (ent / "ostree-1.conf").write_text(bls("TGOS 45.20261101-tgos.0.0.9 (ostree:1)", "1", CSUM1, KVER1, opts1))
    # deployments and their kargs.d files
    add_deployment(sysroot, CSUM0, COMMIT0, PROTECTED)
    add_deployment(sysroot, CSUM1, COMMIT1, old_protected)
    (root / be.KARGS_DIR_REL).mkdir(parents=True)
    (root / be.KARGS_DIR_REL / be.KARGS_FILE_NAME).write_text(toml_for(PROTECTED))
    return boot, sysroot, root


def regen(system, **kw):
    boot, sysroot, root = system
    kw.setdefault("remount", lambda p: pytest.fail("unexpected remount"))
    return be.regenerate(boot, sysroot, root, **kw)


def test_parse_bls_and_grub_order(system):
    boot, _, _ = system
    edir, entries = be.read_entries(boot)
    assert edir == boot / "loader.1" / "entries"          # loader -> loader.1 symlink followed
    assert [e.name for e in entries] == ["ostree-2.conf", "ostree-1.conf"]
    assert entries[0].ostree_index == 0 and entries[1].ostree_index == 1
    assert entries[0].ostree_arg == f"/ostree/boot.1/default/{CSUM0}/0"
    assert entries[0].initrd == [f"/ostree/default-{CSUM0}/initramfs-{KVER0}.img"]


def test_vercmp_matches_rpm_semantics():
    assert be._vercmp("10", "9") == 1
    assert be._vercmp("7.3.5-ogc3.1.fc45", "7.3.10-ogc1.fc45") == -1
    assert be._vercmp("1.0~rc1", "1.0") == -1
    assert be._vercmp("2", "2") == 0


def test_regenerate_creates_block_with_general_entries(system):
    boot, _, _ = system
    res = regen(system)
    assert res.changed
    cfg = (boot / "grub2" / "custom.cfg").read_text()
    assert cfg.startswith(be.BEGIN_MARK) and cfg.rstrip().endswith(be.END_MARK)
    ids = be.block_entry_ids(cfg)
    assert [i for i, _ in ids] == ["tgos-general-0", "tgos-general-1", KEY_ID]  # default first, rollback second
    assert ids[0][1] == "TGOS 45.20261125-tgos.0.1.0 (ostree:0) - General (developer) mode"
    g0, g1 = res.general
    assert g0["source"] == "ostree-2.conf" and g1["source"] == "ostree-1.conf"
    for g in (g0, g1):
        toks = be.split_options(g["options"])
        assert toks[-1] == "tgos.mode=general"
        for p in PROTECTED:
            assert p not in toks
        assert not any(t.startswith("lsm=") for t in toks)                    # per-deployment lsm removed too
        for keep in ("rw", "rhgb", "quiet", "root=UUID=6f1ac0de-1111-4222-8333-944455556666", "rootflags=subvol=root"):
            assert keep in toks
        assert any(t.startswith("ostree=/ostree/boot.1/default/") for t in toks)
    assert f"\tlinux ($root)/ostree/default-{CSUM0}/vmlinuz-{KVER0} rw rhgb quiet" in cfg
    assert f"\tinitrd ($root)/ostree/default-{CSUM0}/initramfs-{KVER0}.img" in cfg
    assert 'set default="${next_entry}"' in cfg and "save_env next_entry" in cfg
    assert cfg.count("{") == cfg.count("}")                    # menuentry blocks and ${var} references balanced
    assert cfg.count("\nmenuentry ") == 3 and cfg.count("\n}\n") == 3
    assert [d["tgos_deployment"] for d in res.deployments] == [True, True]


def test_general_cmdline_fails_protected_checks_but_keeps_root(system):
    """The General entry, as GRUB would measure it, must not look like a protected boot."""
    res = regen(system)
    g0 = res.general[0]
    measured = kcmd.parse(f"($root){g0['linux']} {g0['options']}")
    assert measured.last("tgos.mode") == "general"
    assert measured.last("lockdown") is None and measured.last("sysctl.kernel.kexec_load_disabled") is None
    assert measured.last("root") == "UUID=6f1ac0de-1111-4222-8333-944455556666"


def test_idempotent_no_rewrite(system):
    boot, _, _ = system
    regen(system)
    cfg = boot / "grub2" / "custom.cfg"
    st1 = cfg.stat()
    res = regen(system)
    assert not res.changed
    st2 = cfg.stat()
    assert (st1.st_ino, st1.st_mtime_ns) == (st2.st_ino, st2.st_mtime_ns)


def test_preserves_foreign_content_and_replaces_stale_block(system):
    boot, sysroot, _ = system
    cfg = boot / "grub2" / "custom.cfg"
    head = "# my own entries\nmenuentry 'Windows' { chainloader /EFI/Microsoft/Boot/bootmgfw.efi }\n"
    tail = "set timeout=10\n"
    cfg.write_text(head + be.BEGIN_MARK + "\nmenuentry 'old' --id tgos-general-0 {\n}\n" + be.END_MARK + "\n" + tail)
    res = regen(system)
    assert res.changed
    text = cfg.read_text()
    assert text.startswith(head) and text.endswith(tail)
    assert text.count(be.BEGIN_MARK) == 1 and "'old'" not in text
    # a new deployment appears (staged update finalized): block follows, foreign content still intact
    ent = boot / "loader.1" / "entries"
    add_deployment(sysroot, "e5" * 32, "f6" * 32, PROTECTED)
    (ent / "ostree-3.conf").write_text(bls("TGOS 45.20261202-tgos.0.1.1 (ostree:0)", "3", "e5" * 32, KVER0,
                                           f"{BASE_OPTS} ostree=/ostree/boot.1/default/{'e5' * 32}/0 " + " ".join(PROTECTED)))
    res = regen(system)
    assert res.changed
    text = cfg.read_text()
    assert [i for i, _ in be.block_entry_ids(text)] == ["tgos-general-0", "tgos-general-1", "tgos-general-2", KEY_ID]
    assert "TGOS 45.20261202-tgos.0.1.1 (ostree:0) - General" in text
    assert text.startswith(head) and text.endswith(tail)


def test_appends_after_existing_content_without_trailing_newline(system):
    boot, _, _ = system
    cfg = boot / "grub2" / "custom.cfg"
    cfg.write_text("set foo=bar")
    regen(system)
    assert cfg.read_text().startswith("set foo=bar\n" + be.BEGIN_MARK)


def test_duplicate_blocks_collapsed(system):
    boot, _, _ = system
    cfg = boot / "grub2" / "custom.cfg"
    blk = be.BEGIN_MARK + "\n" + be.END_MARK + "\n"
    cfg.write_text("a\n" + blk + "b\n" + blk + "c\n")
    regen(system)
    text = cfg.read_text()
    assert text.count(be.BEGIN_MARK) == 1 and text.startswith("a\n") and "b\n" in text and text.endswith("c\n")


def test_unterminated_block_is_refused(system):
    boot, _, _ = system
    cfg = boot / "grub2" / "custom.cfg"
    cfg.write_text("keep me\n" + be.BEGIN_MARK + "\nmenuentry x {\n}\n")
    with pytest.raises(be.BootEntriesError):
        regen(system)
    assert cfg.read_text().startswith("keep me\n")


def test_readonly_boot_remounted_privately_only_when_writing(system, monkeypatch):
    boot, sysroot, root = system
    calls = []
    monkeypatch.setattr(be, "is_readonly", lambda p: True)
    res = be.regenerate(boot, sysroot, root, remount=lambda p: calls.append(p) or p)
    assert res.changed and len(calls) == 1 and res.notes
    res = be.regenerate(boot, sysroot, root, remount=lambda p: calls.append(p) or p)
    assert not res.changed and len(calls) == 1                 # unchanged -> no remount at all


def test_dry_run_writes_nothing(system):
    boot, _, _ = system
    res = regen(system, dry_run=True)
    assert res.changed and not (boot / "grub2" / "custom.cfg").exists()
    assert be.BEGIN_MARK in res.block


def test_atomic_write_leaves_no_temp_files(system):
    boot, _, _ = system
    regen(system)
    leftovers = [p.name for p in (boot / "grub2").iterdir() if p.name != "custom.cfg"]
    assert leftovers == []
    assert oct((boot / "grub2" / "custom.cfg").stat().st_mode & 0o777) == "0o644"


def test_unresolvable_deployments_get_no_entry_and_none_resolvable_changes_nothing(system):
    """Round 4 (L3): a deployment whose root cannot be found under the sysroot cannot be shown to be a TGOS deployment,
    so it gets no General entry (before round 4 the running image's parameter set was used for it, whatever image it
    was). If no deployment root can be found at all (sysroot unusable), regenerate fails and leaves custom.cfg exactly
    as it was."""
    boot, sysroot, root = system
    import shutil
    cfg = boot / "grub2" / "custom.cfg"
    regen(system)
    before = cfg.read_bytes()
    # the rollback's bootlink disappears: only the default deployment keeps its entry, id unchanged
    (sysroot / "ostree" / "boot.1" / "default" / CSUM1 / "0").unlink()
    res = regen(system)
    assert [g["id"] for g in res.general] == ["tgos-general-0"]
    assert any(n.startswith("ostree-1.conf (") and "cannot tell" in n for n in res.notes)
    assert [i for i, _ in be.block_entry_ids(cfg.read_text())] == ["tgos-general-0", KEY_ID]
    assert [d["tgos_deployment"] for d in res.deployments] == [True, None]
    # no deployment resolvable: error, file untouched
    cfg.write_bytes(before)
    shutil.rmtree(sysroot)
    with pytest.raises(be.BootEntriesError, match="none of the 2 ostree deployments"):
        be.regenerate(boot, sysroot, root, remount=lambda p: pytest.fail("no remount"))
    assert cfg.read_bytes() == before


def test_classic_non_ostree_entries_and_canonical_fallback(tmp_path):
    boot = tmp_path / "boot"
    (boot / "grub2").mkdir(parents=True)
    ent = boot / "loader" / "entries"
    ent.mkdir(parents=True)
    mid = "0123456789abcdef0123456789abcdef"
    for kver in ("7.2.11-300.fc45.x86_64", "7.3.1-200.fc45.x86_64"):
        (ent / f"{mid}-{kver}.conf").write_text(
            f"title Fedora Linux ({kver}) 45\nversion {kver}\nlinux /vmlinuz-{kver}\ninitrd /initramfs-{kver}.img\n"
            f"options root=UUID=1 ro rhgb quiet lockdown=integrity lsm=lockdown,yama,bpf tgos.mode=protected\n")
    (ent / f"{mid}-0-rescue.conf").write_text("title Rescue\nversion 0-rescue\nlinux /vmlinuz-0-rescue\noptions root=UUID=1 ro\n")
    canonical = be.load_canonical(Path(__file__).resolve().parents[1] / "data" / "protected-kargs.conf")
    assert "lsm" in canonical.any_value_keys and "lockdown=integrity" in canonical.tokens
    res = be.regenerate(boot, tmp_path / "nosysroot", tmp_path / "noroot", fallback=canonical,
                        remount=lambda p: pytest.fail("no remount"))
    assert [g["source"] for g in res.general] == [f"{mid}-7.3.1-200.fc45.x86_64.conf",
                                                  f"{mid}-7.2.11-300.fc45.x86_64.conf", f"{mid}-0-rescue.conf"]
    assert res.general[0]["options"] == "root=UUID=1 ro rhgb quiet tgos.mode=general"


def test_quoting_and_quoted_parameters(system):
    boot, _, _ = system
    ent = boot / "loader.1" / "entries"
    p = ent / "ostree-2.conf"
    text = p.read_text().replace("title TGOS 45.20261125-tgos.0.1.0 (ostree:0)", "title Bob's TGOS (ostree:0)")
    text = text.replace("options rw", 'options rw dyndbg="file foo.c +p"')
    p.write_text(text)
    res = regen(system)
    cfg = (boot / "grub2" / "custom.cfg").read_text()
    assert "menuentry 'Bob'\\''s TGOS (ostree:0) - General (developer) mode' --id tgos-general-0" in cfg
    assert 'dyndbg="file foo.c +p"' in res.general[0]["options"]
    assert be.block_entry_ids(cfg)[0] == ("tgos-general-0", "Bob's TGOS (ostree:0) - General (developer) mode")


def test_parameter_name_normalisation():
    ps = be.ProtectedSet(tokens=["module.sig_enforce=1"])
    assert ps.matches("module.sig-enforce=1")
    assert not ps.matches("module.sig_enforce=0")
    assert ps.matches("tgos.mode=anything")


def test_kargs_toml_architecture_filter(tmp_path):
    f = tmp_path / "k.toml"
    f.write_text('kargs = ["a=1", "b=2 c=3"]\nmatch-architectures = ["aarch64"]\n')
    assert be.load_kargs_toml(f, arch="x86_64") == []
    assert be.load_kargs_toml(f, arch="aarch64") == ["a=1", "b=2", "c=3"]
    f.write_text('kargs = "not-a-list"\n')
    with pytest.raises(be.BootEntriesError):
        be.load_kargs_toml(f)


def test_status_reports_staleness(system):
    boot, sysroot, root = system
    st = be.status(boot, sysroot, root)
    assert not st["block_present"] and not st["up_to_date"]
    assert [e["tgos_mode"] for e in st["default_entries"]] == ["protected", "protected"]
    regen(system)
    st = be.status(boot, sysroot, root)
    assert st["block_present"] and st["up_to_date"] and len(st["general_entries"]) == 2
    assert [e["general_id"] for e in st["default_entries"]] == ["tgos-general-0", "tgos-general-1"]
    assert st["tgos_deployments"] == 2


def test_no_entries_is_an_error(tmp_path):
    boot = tmp_path / "boot"
    (boot / "grub2").mkdir(parents=True)
    (boot / "loader" / "entries").mkdir(parents=True)
    with pytest.raises(be.BootEntriesError):
        be.regenerate(boot, tmp_path, tmp_path, remount=lambda p: p)


def test_cli_dry_run(system, capsys):
    boot, sysroot, _ = system
    rc = be.main(["regenerate", "--dry-run", "--boot", str(boot), "--sysroot", str(sysroot)])
    out = capsys.readouterr().out
    assert rc == 0 and be.BEGIN_MARK in out and "tgos-general-1" in out


def _gen_kargs(tmp_path, config_lines, kver=KVER_018):
    """Run the image build's kargs.d generator (image/build/gen-kargs.py) against a fake /usr/lib/modules."""
    import subprocess
    import sys

    repo = Path(__file__).resolve().parents[1]
    kdir = tmp_path / "modules" / kver
    kdir.mkdir(parents=True)
    (kdir / "vmlinuz").write_bytes(b"")
    (kdir / "config").write_text("\n".join(config_lines) + "\n")
    out = tmp_path / "10-tgos-protected.toml"
    proc = subprocess.run([sys.executable, str(repo / "image" / "build" / "gen-kargs.py"), "--conf",
                           str(repo / "data" / "protected-kargs.conf"), "--modules", str(tmp_path / "modules"),
                           "--out", str(out), "--report", str(tmp_path / "report.json")],
                          capture_output=True, text=True)
    return proc, out


OGC_CONFIG = ['CONFIG_LSM="yama,integrity,selinux,bpf,landlock,ipe"', "CONFIG_BPF_LSM=y",
              "CONFIG_SECURITY_LOCKDOWN_LSM=y", "CONFIG_SECURITY_LOCKDOWN_LSM_EARLY=y"]


@pytest.mark.parametrize("kver", [KVER0, KVER_018])
def test_generated_kargs_d_is_what_bootentries_strips(tmp_path, kver):
    """gen-kargs.py output (the image's kargs.d file) parses with load_kargs_toml, carries every canonical
    parameter with @LSM@ resolved (bpf present, lockdown named), and a General entry built from it keeps none."""
    proc, out = _gen_kargs(tmp_path, OGC_CONFIG, kver)
    assert proc.returncode == 0, proc.stderr
    kargs = be.load_kargs_toml(out, arch="x86_64")
    assert be.load_kargs_toml(out, arch="aarch64") == []          # x86-only parameter set
    assert "lsm=lockdown,yama,integrity,selinux,bpf,landlock,ipe" in kargs
    canonical = be.load_canonical(Path(__file__).resolve().parents[1] / "data" / "protected-kargs.conf")
    assert sorted(kargs) == sorted(canonical.tokens + ["lsm=lockdown,yama,integrity,selinux,bpf,landlock,ipe"])
    opts, removed = be.general_options("rw root=UUID=x " + " ".join(kargs), be.ProtectedSet(tokens=kargs))
    assert opts == "rw root=UUID=x tgos.mode=general" and sorted(removed) == sorted(kargs)


def test_gen_kargs_appends_bpf_and_refuses_unsuitable_kernels(tmp_path):
    proc, out = _gen_kargs(tmp_path / "a", ['CONFIG_LSM="lockdown,yama,selinux"', "CONFIG_BPF_LSM=y",
                                            "CONFIG_SECURITY_LOCKDOWN_LSM=y"])
    assert proc.returncode == 0, proc.stderr
    assert "lsm=lockdown,yama,selinux,bpf" in be.load_kargs_toml(out, arch="x86_64")
    proc, _ = _gen_kargs(tmp_path / "b", ['CONFIG_LSM="lockdown,yama,selinux,bpf"', "CONFIG_SECURITY_LOCKDOWN_LSM=y"])
    assert proc.returncode != 0 and "CONFIG_BPF_LSM" in proc.stderr
    proc, _ = _gen_kargs(tmp_path / "c", ['CONFIG_LSM="yama,selinux,bpf"', "CONFIG_BPF_LSM=y"])
    assert proc.returncode != 0 and "LOCKDOWN" in proc.stderr


def _grub_script_check():
    import shutil

    return shutil.which("grub2-script-check") or shutil.which("grub-script-check")


@pytest.mark.skipif(_grub_script_check() is None, reason="grub2-script-check (grub2-tools) not installed")
def test_custom_cfg_is_valid_grub_script(system):
    """The whole custom.cfg GRUB will source (foreign entries + TGOS block, titles with quotes, quoted options)
    passes GRUB's own parser; a truncated block does not (negative control: the checker really checks)."""
    import subprocess

    boot, _, _ = system
    ent = boot / "loader.1" / "entries"
    (ent / "ostree-2.conf").write_text(bls("TGOS 45 it's \"quoted\" (ostree:0)", "2", CSUM0, KVER0,
                                           f'{BASE_OPTS} ostree=/ostree/boot.1/default/{CSUM0}/0 '
                                           'acpi_osi="!Windows 2012" ' + " ".join(PROTECTED)))
    cfg = boot / "grub2" / "custom.cfg"
    cfg.write_text("# own entries\nmenuentry 'Windows' { chainloader /EFI/Microsoft/Boot/bootmgfw.efi }\n")
    regen(system)
    check = _grub_script_check()
    good = subprocess.run([check, str(cfg)], capture_output=True, text=True)
    assert good.returncode == 0, good.stdout + good.stderr
    broken = cfg.parent / "broken.cfg"
    broken.write_text("\n".join(cfg.read_text().rsplit("\n}\n", 1)))       # drop the last entry's closing brace
    bad = subprocess.run([check, str(broken)], capture_output=True, text=True)
    assert bad.returncode != 0
    unguarded = cfg.parent / "unguarded.cfg"
    unguarded.write_text(cfg.read_text().rsplit("fi\n", 1)[0] + be.END_MARK + "\n")   # drop the last guard's 'fi'
    bad = subprocess.run([check, str(unguarded)], capture_output=True, text=True)
    assert bad.returncode != 0


# --------------------------------------------------------------------------------------------------------------------
# Round 4, L3: General entries only for TGOS deployments, block removed when there is none, kernel-file guard per
# entry, ids tied to the deployment index, `tgos bootentries remove` (evidence/M5/leave-test-0.1.1.txt, E-039)
# --------------------------------------------------------------------------------------------------------------------
CSUM_B, COMMIT_B = "b9" * 32, "ba" * 32          # stock Bazzite deployment (no TGOS kargs.d file)


def leave_tgos(system, rollback_is_tgos=True):
    """The state after `bootc switch` to stock Bazzite was finalized: the default deployment (ostree:0) is Bazzite (no
    /usr/lib/bootc/kargs.d/10-tgos-protected.toml, no protected parameters: bootc applies the kargs.d difference,
    E-039); the rollback (ostree:1) is the TGOS deployment booted before. rollback_is_tgos=False: a later Bazzite update
    pruned it too, so two Bazzite deployments remain."""
    boot, sysroot, _ = system
    ent = boot / "loader.1" / "entries"
    add_deployment(sysroot, CSUM_B, COMMIT_B, None)
    (ent / "ostree-2.conf").write_text(bls("Bazzite (ostree:0)", "2", CSUM_B, KVER0,
                                           f"{BASE_OPTS} ostree=/ostree/boot.1/default/{CSUM_B}/0"))
    if rollback_is_tgos:
        (ent / "ostree-1.conf").write_text(bls("TGOS 45.20261125-tgos.0.1.0 (ostree:1)", "1", CSUM0, KVER0,
                                               f"{BASE_OPTS} ostree=/ostree/boot.1/default/{CSUM0}/0 " + " ".join(PROTECTED)))
    else:
        csum, commit = "c7" * 32, "c8" * 32
        add_deployment(sysroot, csum, commit, None)
        (ent / "ostree-1.conf").write_text(bls("Bazzite (ostree:1)", "1", csum, KVER1,
                                               f"{BASE_OPTS} ostree=/ostree/boot.1/default/{csum}/0"))


def test_leaving_tgos_removes_the_block_and_writes_no_entry_for_the_stock_deployment(system):
    """L3: during `bootc switch` to stock Bazzite TGOS's shutdown unit regenerated the block and wrote 'Bazzite
    (ostree:0) - General (developer) mode', and the block stayed behind for good. Now the stock deployment gets no
    entry, and since the default (next-boot) deployment is not TGOS - nothing would maintain the block on it - the
    whole block goes, although the TGOS deployment booted before is still installed as the rollback."""
    boot, _, _ = system
    cfg = boot / "grub2" / "custom.cfg"
    cfg.write_text("# mine\n")
    regen(system)                                          # the block TGOS wrote while it was the default
    leave_tgos(system)                                     # the state its shutdown unit finds after finalization
    res = regen(system)
    assert res.changed and res.block_removed and res.general == [] and cfg.read_text() == "# mine\n"
    assert [e["id"] for e in res.removed] == ["tgos-general-0", "tgos-general-1", KEY_ID]
    assert [(d["tgos_deployment"], d["general_id"]) for d in res.deployments] == [(False, None), (True, None)]
    assert any(n.startswith("ostree-2.conf (Bazzite (ostree:0))") and "not a TGOS deployment" in n for n in res.notes)
    assert any(n.startswith("ostree-1.conf (TGOS") and "the default deployment (Bazzite (ostree:0)) is not a TGOS "
               "deployment" in n for n in res.notes)
    assert "the default deployment is not a TGOS deployment: no TGOS block" in res.notes[-1]
    st = be.status(*system)
    assert st["tgos_deployments"] == 1 and not st["block_present"] and st["up_to_date"]


def test_status_flags_a_leftover_block_after_leaving_tgos(system, capsys):
    boot, sysroot, root = system
    regen(system)
    leave_tgos(system)
    st = be.status(boot, sysroot, root)
    assert st["block_present"] and st["up_to_date"] is False
    assert [e["general_id"] for e in st["default_entries"]] == [None, None]
    assert be.main(["status", "--boot", str(boot), "--sysroot", str(sysroot)]) == 1
    assert "(the default deployment is not TGOS), but a TGOS block is present: STALE" in capsys.readouterr().out
    regen(system)                                          # the shutdown unit's run: block removed
    assert be.main(["status", "--boot", str(boot), "--sysroot", str(sysroot)]) == 0
    assert "(the default deployment is not TGOS) and no TGOS block: up to date" in capsys.readouterr().out


def test_entering_tgos_gives_entries_only_to_tgos_deployments(system):
    """After `bootc switch` from stock Bazzite to TGOS: the default deployment is TGOS, the rollback is Bazzite. Only
    the TGOS deployment gets a General entry; its id is its index (0)."""
    boot, sysroot, _ = system
    add_deployment(sysroot, CSUM_B, COMMIT_B, None)
    (boot / "loader.1" / "entries" / "ostree-1.conf").write_text(
        bls("Bazzite (ostree:1)", "1", CSUM_B, KVER1, f"{BASE_OPTS} ostree=/ostree/boot.1/default/{CSUM_B}/0"))
    res = regen(system)
    assert [g["id"] for g in res.general] == ["tgos-general-0"]
    assert "Bazzite (ostree:1) - General" not in (boot / "grub2" / "custom.cfg").read_text()


def test_block_removed_when_no_deployment_is_tgos_rest_byte_for_byte(system):
    """L3: with no TGOS deployment left, regenerate removes the whole block; every other byte of custom.cfg stays,
    including CRLF line ends, bytes that are not UTF-8 and a missing final newline."""
    boot, _, _ = system
    cfg = boot / "grub2" / "custom.cfg"
    regen(system)                                              # block for the two TGOS deployments of the fixture
    head = b"# mine\r\nmenuentry 'Windows' { chainloader /EFI/Microsoft/Boot/bootmgfw.efi }\r\n# caf\xe9 latin-1\n"
    tail = b"set timeout=7"
    cfg.write_bytes(head + cfg.read_bytes() + tail)
    leave_tgos(system, rollback_is_tgos=False)
    res = regen(system)
    assert res.changed and res.block_removed and res.general == [] and res.block == ""
    assert [e["id"] for e in res.removed] == ["tgos-general-0", "tgos-general-1", KEY_ID]
    assert cfg.read_bytes() == head + tail
    st = be.status(*system)
    assert st["tgos_deployments"] == 0 and not st["block_present"] and st["up_to_date"]
    assert not regen(system).changed                           # idempotent: nothing left to remove


def test_no_tgos_deployment_and_no_custom_cfg_creates_nothing(system):
    boot, _, _ = system
    leave_tgos(system, rollback_is_tgos=False)
    res = regen(system)
    assert not res.changed and not res.block_removed and not (boot / "grub2" / "custom.cfg").exists()


def test_status_flags_a_leftover_block_when_no_deployment_is_tgos(system, capsys):
    boot, sysroot, root = system
    regen(system)
    leave_tgos(system, rollback_is_tgos=False)
    st = be.status(boot, sysroot, root)
    assert st["tgos_deployments"] == 0 and st["block_present"] and st["up_to_date"] is False
    assert [e["tgos_deployment"] for e in st["default_entries"]] == [False, False]
    assert be.main(["status", "--boot", str(boot), "--sysroot", str(sysroot)]) == 1
    assert "no TGOS deployment, but a TGOS block is present: STALE" in capsys.readouterr().out


def test_each_menuentry_is_guarded_by_a_file_test_on_its_kernel(system):
    """L3: `if [ -f ($root)<kernel> ]; then menuentry ... fi`, so an entry whose kernel was pruned from /boot is not
    offered."""
    boot, _, _ = system
    res = regen(system)
    lines = (boot / "grub2" / "custom.cfg").read_text().splitlines()
    starts = [n for n, line in enumerate(lines) if line.startswith("menuentry ") and " --id tgos-general-" in line]
    assert len(starts) == 2
    for n, g in zip(starts, res.general):
        assert lines[n - 1] == f"if [ -f ($root){g['linux']} ]; then"
        close = lines.index("}", n)
        assert lines[close + 1] == "fi"
        assert lines[n + 4] == f"\tlinux ($root){g['linux']} {g['options']}"
    assert lines.count("fi") == 6                              # next_entry, menu time, two guards, key entry, fallback


def test_guarded_menuentry_text_is_what_grub_measured_before(system):
    """The guard adds a 'grub_cmd: [ -f ... ]' event; the menuentry definition itself, which GRUB measures into PCR 8
    as its source text, must be byte for byte what round 3 wrote (format of the genuine tgos-dev logs)."""
    boot, _, _ = system
    res = regen(system)
    text = (boot / "grub2" / "custom.cfg").read_text()
    for g in res.general:
        old = (f"menuentry '{g['title']}' --id {g['id']} --unrestricted {{\n\tinsmod all_video\n\tset gfxpayload=keep\n"
               f"\tinsmod gzio\n\tlinux ($root){g['linux']} {g['options']}\n"
               f"\tinitrd {' '.join('($root)' + p for p in g['initrd'])}\n}}\n")
        assert f"if [ -f ($root){g['linux']} ]; then\n{old}fi\n" in text


def test_unsafe_kernel_path_is_not_written_into_grub_script(system):
    boot, _, _ = system
    p = boot / "loader.1" / "entries" / "ostree-1.conf"
    p.write_text(p.read_text().replace(f"linux /ostree/default-{CSUM1}/vmlinuz-{KVER1}",
                                       f"linux /ostree/default-{CSUM1}/vmlinuz-{KVER1};insmod${{x}}"))
    res = regen(system)
    assert [g["id"] for g in res.general] == ["tgos-general-0"]
    assert ";insmod" not in (boot / "grub2" / "custom.cfg").read_text()
    assert any("cannot be written safely" in n for n in res.notes)


def test_composefs_deployments_cannot_be_shown_to_be_tgos(tmp_path):
    """bootc's composefs backend has no ostree= bootlink to inspect: no General entry rather than a guess."""
    boot = tmp_path / "boot"
    (boot / "grub2").mkdir(parents=True)
    ent = boot / "loader" / "entries"
    ent.mkdir(parents=True)
    (ent / "bootc-1.conf").write_text("title X\nversion 1\nlinux /vmlinuz\noptions root=UUID=1 composefs=abc tgos.mode=protected\n")
    res = be.regenerate(boot, tmp_path / "sysroot", tmp_path / "root", fallback=be.ProtectedSet(tokens=["a=1"]),
                        remount=lambda p: pytest.fail("no remount"))
    assert res.general == [] and not res.changed and "composefs" in res.notes[0]


def test_ids_follow_the_deployment_index_across_a_finalized_update(system):
    """A pending one-shot `tgos mode general` (next_entry=tgos-general-0) keeps meaning "the default deployment in
    General mode" when a staged update is finalized and becomes deployment 0; a non-TGOS deployment in between keeps
    its index (no entry), so later ids do not shift."""
    boot, sysroot, _ = system
    regen(system)
    add_deployment(sysroot, "e5" * 32, "f6" * 32, PROTECTED)
    (boot / "loader.1" / "entries" / "ostree-3.conf").write_text(
        bls("TGOS 45.20261210-tgos.0.1.2 (ostree:0)", "3", "e5" * 32, KVER0,
            f"{BASE_OPTS} ostree=/ostree/boot.1/default/{'e5' * 32}/0 " + " ".join(PROTECTED)))
    add_deployment(sysroot, CSUM_B, COMMIT_B, None)
    p = boot / "loader.1" / "entries" / "ostree-2.conf"          # the middle deployment is now a Bazzite one
    p.write_text(bls("Bazzite (ostree:1)", "2", CSUM_B, KVER0, f"{BASE_OPTS} ostree=/ostree/boot.1/default/{CSUM_B}/0"))
    res = regen(system)
    assert [(g["id"], g["source"]) for g in res.general] == [("tgos-general-0", "ostree-3.conf"),
                                                             ("tgos-general-2", "ostree-1.conf")]


def test_a_staged_update_from_7_3_5_to_7_3_6(system, esp):
    """0.1.7 (kernel 7.3.5) runs, and the update to 0.1.8 (base 45.20261207, kernel 7.3.6) is staged. ostree writes its BLS
    entries only at the shutdown, into the other loader folder, and switches the link. The shutdown unit's run then gives the
    new default deployment tgos-general-0 with the 7.3.6 kernel and keeps 7.3.5 as tgos-general-1; the key entry and the key
    file belong to the kernel that starts next (the 0.1.8 base keeps the same certificate, data/wellknown-keys/index.json)."""
    boot, sysroot, root = system
    regen(system)
    cfg = boot / "grub2" / "custom.cfg"
    before = cfg.read_bytes()
    csum, commit = "e7" * 32, "f8" * 32
    new = add_deployment(sysroot, csum, commit, PROTECTED, bootversion=0)          # staged: deployed, no BLS entry yet
    assert not regen(system).changed and cfg.read_bytes() == before
    add_deployment(sysroot, CSUM0, COMMIT0, PROTECTED, bootversion=0)              # finalization at the shutdown
    ent = boot / "loader.0" / "entries"
    for f in ent.iterdir():
        f.unlink()
    (ent / "ostree-2.conf").write_text(bls("TGOS 45.20261207-tgos.0.1.8 (ostree:0)", "2", csum, KVER_018,
                                           f"{BASE_OPTS} ostree=/ostree/boot.0/default/{csum}/0 " + " ".join(PROTECTED)))
    (ent / "ostree-1.conf").write_text(bls("TGOS 45.20261125-tgos.0.1.7 (ostree:1)", "1", CSUM0, KVER0,
                                           f"{BASE_OPTS} ostree=/ostree/boot.0/default/{CSUM0}/0 " + " ".join(PROTECTED)))
    (boot / "loader").unlink()
    os.symlink("loader.0", boot / "loader")
    assert be.status(*system)["up_to_date"] is False
    res = regen(system)
    assert res.changed and [(g["id"], g["linux"]) for g in res.general] == [
        ("tgos-general-0", f"/ostree/default-{csum}/vmlinuz-{KVER_018}"), ("tgos-general-1", f"/ostree/default-{CSUM0}/vmlinuz-{KVER0}")]
    text = cfg.read_text()
    assert f"if [ -f ($root)/ostree/default-{csum}/vmlinuz-{KVER_018} ]; then" in text and f"vmlinuz-{KVER1}" not in text
    assert be.block_entry_ids(text)[-1][0] == KEY_ID and f"{UB_CN} and [Fingerprint] {UB_ROW1}" in text
    assert res.key_file["state"] == "current" and (new / "usr/etc/pki/akmods/certs/akmods-ublue.der").read_bytes() == CERT
    assert be.status(*system)["up_to_date"]


def test_bootentries_remove_cli(system, monkeypatch, capsys):
    """`tgos bootentries remove`: deletes every TGOS block, leaves every other byte; exit 0 with or without a block;
    prints what it removed; refuses (exit 1, file untouched) an unterminated block; needs root unless --dry-run."""
    boot, sysroot, _ = system
    cfg = boot / "grub2" / "custom.cfg"
    regen(system)
    block = cfg.read_bytes()
    head, tail = b"menuentry 'Windows' {\r\n chainloader x\r\n}\r\n\xff\n", b"\n# end\n"
    cfg.write_bytes(head + block + b"middle\n" + block + tail)  # two blocks: both go
    monkeypatch.setattr(be, "is_readonly", lambda p: False)
    monkeypatch.setattr(be.os, "geteuid", lambda: 1000)
    assert be.main(["remove", "--boot", str(boot)]) == 2       # not root
    assert be.main(["remove", "--dry-run", "--boot", str(boot)]) == 0
    assert "would remove" in capsys.readouterr().out and cfg.read_bytes() == head + block + b"middle\n" + block + tail
    monkeypatch.setattr(be.os, "geteuid", lambda: 0)
    assert be.main(["remove", "--boot", str(boot)]) == 0
    out = capsys.readouterr().out
    assert "removed the TGOS General-mode block: tgos-general-0 (" in out and "tgos-general-1 (" in out
    assert cfg.read_bytes() == head + b"middle\n" + tail
    assert be.main(["remove", "--boot", str(boot)]) == 0       # nothing left: still exit 0
    assert "no TGOS block present" in capsys.readouterr().out
    cfg.unlink()
    assert be.main(["remove", "--boot", str(boot)]) == 0 and not cfg.exists()   # no custom.cfg at all
    cfg.write_bytes(b"keep\n" + be.BEGIN_MARK.encode() + b"\nmenuentry x {\n}\n")
    assert be.main(["remove", "--boot", str(boot)]) == 1
    assert cfg.read_bytes() == b"keep\n" + be.BEGIN_MARK.encode() + b"\nmenuentry x {\n}\n"


def test_bootentries_remove_json(system, monkeypatch, capsys):
    boot, _, _ = system
    regen(system)
    monkeypatch.setattr(be.os, "geteuid", lambda: 0)
    monkeypatch.setattr(be, "is_readonly", lambda p: False)
    assert be.main(["remove", "--json", "--boot", str(boot)]) == 0
    doc = json.loads(capsys.readouterr().out)
    assert doc["block_removed"] and [e["id"] for e in doc["removed"]] == ["tgos-general-0", "tgos-general-1", KEY_ID]
    assert (boot / "grub2" / "custom.cfg").read_bytes() == b""


def test_regenerate_keeps_crlf_and_non_utf8_content_outside_the_block(system):
    """Byte-exact editing (round 4): before, custom.cfg was read with newline translation and rewritten, turning
    CRLF into LF in the user's own entries."""
    boot, _, _ = system
    cfg = boot / "grub2" / "custom.cfg"
    own = b"menuentry 'Windows' {\r\n\tchainloader /EFI/Microsoft/Boot/bootmgfw.efi\r\n}\r\n# \xe9\n"
    cfg.write_bytes(own)
    regen(system)
    assert cfg.read_bytes().startswith(own + be.BEGIN_MARK.encode())


# --------------------------------------------------------------------------------------------------------------------
# 0.1.8: the way back to the key screen (DEVELOPMENT.md E-063, evidence/fixes/real-pc/menu). A PC that does not trust the
# TGOS kernel's key cannot start TGOS; the block's last entry leads to shim's MokManager and is GRUB's fallback.
# --------------------------------------------------------------------------------------------------------------------
KEY_FILE = "TGOS-KERNEL-KEY.cer"                  # the installer writes the same name (image/installer)


def der(body: bytes) -> bytes:
    """The outside of a DER certificate, which is all that kernel_certificate() looks at: SEQUENCE, two-byte length, content."""
    return b"\x30\x82" + len(body).to_bytes(2, "big") + body


@pytest.fixture
def esp(system, monkeypatch):
    """The EFI partition of the fake system, shared with Windows, mounted at /boot/efi; the image's certificate."""
    boot, sysroot, _ = system
    d = boot / "efi"
    for name in ("EFI/fedora/mmx64.efi", "EFI/fedora/grubx64.efi", "EFI/Microsoft/Boot/bootmgfw.efi"):
        (d / name).parent.mkdir(parents=True, exist_ok=True)
        (d / name).write_bytes(name.encode())
    real = os.path.ismount
    monkeypatch.setattr(os.path, "ismount", lambda p: str(p) == str(d) or real(p))
    return d


def tree(d: Path) -> dict[str, bytes]:
    return {str(f.relative_to(d)): f.read_bytes() for f in sorted(d.rglob("*")) if f.is_file()}


def key_part(system) -> list[str]:
    """The lines of custom.cfg that belong to the key entry."""
    lines = (system[0] / "grub2" / "custom.cfg").read_text().splitlines()
    start = next((n for n, line in enumerate(lines) if line.startswith("if ") and "lockdown" in line), None)
    assert start is not None, "the block has no key entry"
    return lines[start:lines.index(be.END_MARK)]


def in_bash(system, tail: str, **env) -> str:
    """The key entry's part run by bash, in which its `if`, `[ ... ]`, `!` and `until` mean the same as in GRUB (tests/
    test_hands_on.py does that too). Only a menuentry and `set name=value` are written differently there."""
    part = "\n".join(key_part(system))
    part, n = re.subn(r"^menuentry '[^']*' --id tgos-enroll-key \{$", "offered=yes\ntgos_enroll_key() {", part, flags=re.M)
    assert n == 1
    part = re.sub(r"^(\s*)set (\w+=)", r"\1\2", part, flags=re.M)
    out = subprocess.run(["bash", "-c", f"offered=no\n{part}\n{tail}"], capture_output=True, text=True,
                         env={"PATH": os.environ["PATH"], **env})
    assert out.returncode == 0 and not out.stderr, out.stderr
    return out.stdout


def test_key_entry_comes_last_is_never_the_default_and_asks_for_a_grub_password(system):
    regen(system)
    cfg = (system[0] / "grub2" / "custom.cfg").read_text()
    ids = be.block_entry_ids(cfg)
    assert ids[-1][0] == KEY_ID and [i for i, _ in ids].count(KEY_ID) == 1
    assert re.findall(r"set default=(.*)", cfg) == ['"${next_entry}"']           # only what somebody asked for once
    heads = {line.split(" --id ")[1].split()[0]: line for line in cfg.splitlines() if line.startswith("menuentry ")}
    # With superusers set GRUB lets anybody start an --unrestricted entry: that must not include trusting a new key.
    assert "--unrestricted" not in heads[KEY_ID] and "--users" not in heads[KEY_ID]
    assert "--unrestricted" in heads["tgos-general-0"]


def test_key_entry_says_what_to_do_on_one_screen(system):
    """What MokManager shows (shim 16.1; pictures in evidence/fixes/real-pc/menu) in the order in which it comes."""
    regen(system)
    cfg = (system[0] / "grub2" / "custom.cfg").read_text()
    title = be.block_entry_ids(cfg)[-1][1]
    assert "bad shim signature" in title and len(title) <= 74 and title.isascii()     # what an 80-column menu shows
    lines = said(system)
    assert all(len(t) <= 79 and t.isascii() for t in lines), lines
    assert len(lines) <= 25 - 10 - 1, len(lines)               # GRUB's error messages stay visible above it, the cursor below
    text = "\n".join(lines)
    steps = ['"bad shim signature"', "press any key within 10 seconds", "Enroll key from disk", f"The disk with {KEY_FILE}",
             f"4. {KEY_FILE}", "View key 0", "[Fingerprint]", "Continue", "Yes", "Reboot", "Another error, or the same one again",
             "another entry", "Press Esc"]
    assert [text.index(t) for t in steps] == sorted(text.index(t) for t in steps)


def said(system) -> list[str]:
    """What the key entry prints, line by line."""
    return [(shlex.split(line)[1:] or [""])[0] for line in key_part(system) if line.startswith("\techo")]


# What MokManager's "View key 0" shows for CERT under [Subject] and [Fingerprint] (shim 15.8 and 16.1 MokManager.c show_x509_info:
# get_x509_name puts CN first; SHA-1 of the file, ten bytes a row, "%02x "). Written out here, from `openssl x509 -fingerprint -sha1`.
UB_CN, UB_ROW1, UB_ROW2 = "CN=ublue kernel", "2b e9 91 e3 b1 b5 40 70 f4 3d", "80 bb 13 eb c6 57 e5 a3 78 0d"


def test_key_text_asks_to_check_the_key_as_mokmanager_shows_it(system, esp):
    """Prover's F1: MokManager warns "Remember to make sure it is a genuine key before Enrolling it", and the EFI partition can be
    written from Windows. The steps send the person to "View key 0" and name what it must show, and how to say no there: Esc at
    "Enroll the key(s)?" counts as yes in MokManager (console_yes_no returns -1, and only 0 is no)."""
    regen(system)
    text = said(system)
    assert (esp / KEY_FILE).read_bytes() == CERT
    four = next(n for n, t in enumerate(text) if t.startswith(f"  4. {KEY_FILE}"))
    assert text[four] == f"  4. {KEY_FILE}, then View key 0. Go on only if it shows [Subject]"
    assert text[four + 1] == f"     {UB_CN} and [Fingerprint] {UB_ROW1}"
    assert text[four + 2].strip() == UB_ROW2 and text[four + 2].index(UB_ROW2[:2]) == text[four + 1].index(UB_ROW1)
    assert (UB_ROW1 + UB_ROW2).replace(" ", "") == __import__("hashlib").sha1((esp / KEY_FILE).read_bytes()).hexdigest()
    no = text[four + 3]
    assert "Continue, then No" in no and "Continue boot" in no and "Esc would say yes" in no
    assert text[four + 4] == "  5. Continue, then Yes, then Reboot"


def test_key_text_follows_the_certificate_of_the_next_start(system, esp):
    """The text is made from the certificate that the key file is written from, so a new key of the base changes both."""
    boot, sysroot, _ = system
    regen(system)
    add_deployment(sysroot, "e5" * 32, "f6" * 32, PROTECTED)
    put_cert(sysroot / "ostree/deploy/default/deploy" / f"{'f6' * 32}.0", OTHER_CERT)
    (boot / "loader.1" / "entries" / "ostree-3.conf").write_text(
        bls("TGOS 45.20261210-tgos.0.1.8 (ostree:0)", "3", "e5" * 32, KVER_018,
            f"{BASE_OPTS} ostree=/ostree/boot.1/default/{'e5' * 32}/0 " + " ".join(PROTECTED)))
    assert be.status(*system)["up_to_date"] is False                   # the text on the menu would name the wrong key
    regen(system)
    text = "\n".join(said(system))
    assert "CN=fedoraca and [Fingerprint] 2b b0 10 e2 4d 94 c6 32 24 58" in text and "89 ba aa 9e d0 f3 d5 ef 1f 68" in text
    assert UB_ROW1 not in text and (esp / KEY_FILE).read_bytes() == OTHER_CERT
    assert be.status(*system)["up_to_date"]


def test_a_certificate_without_a_readable_name_still_gets_its_fingerprint(system, esp):
    """MokManager shows the fingerprint of any file it accepts; the name only when it can read one (here: none at all)."""
    odd = der(b"\x30\x03\x02\x01\x01" + b"x" * 200)
    put_cert(system[1] / "ostree/deploy/default/deploy" / f"{COMMIT0}.0", odd)
    regen(system)
    text = said(system)
    assert (esp / KEY_FILE).read_bytes() == odd and be.certificate_subject_cn(odd) is None
    row1, row2 = be.mokmanager_fingerprint(odd)
    assert f"     [Fingerprint] {row1}" in text and f"                   {row2}" in text
    assert not any("CN=" in t or "[Subject]" in t for t in text) and len(text) <= 14 and all(len(t) <= 79 for t in text)


SUBJECT_MAX = getattr(be, "KEY_SUBJECT_MAX", 23)     # getattr: this file also runs against 0.1.8's first code, to show what it finds


@pytest.mark.parametrize("cn, shown", [("ublue kernel", True), ("x" * SUBJECT_MAX, True), ("x" * (SUBJECT_MAX + 1), False),
                                       ("ublue\tkernel", False)])
def test_the_name_is_shown_only_where_it_fits(cn, shown):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    import datetime

    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.ORGANIZATION_NAME, "Somebody"), x509.NameAttribute(x509.NameOID.COMMON_NAME, cn)])
    day = datetime.datetime(2026, 12, 15, tzinfo=datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(7)
            .not_valid_before(day).not_valid_after(day + datetime.timedelta(days=1)).sign(key, hashes.SHA256()))
    data = cert.public_bytes(serialization.Encoding.DER)
    assert be.certificate_subject_cn(data) == (cn if shown else None)
    text = be.key_help(data)
    assert len(text) <= 14 and all(len(t) <= 79 and t.isascii() for t in text), text


def test_the_name_reader_never_fails_on_a_damaged_certificate():
    """certificate_subject_cn reads DER by hand: every cut and every changed byte of the real certificate gives a short printable
    name or None, never an exception (security invariant INV-21: malformed input fails closed)."""
    for n in range(len(CERT)):
        assert be.certificate_subject_cn(CERT[:n]) is None
    for n in range(len(CERT)):
        for flip in (0x01, 0x80, 0xFF):
            cn = be.certificate_subject_cn(CERT[:n] + bytes([CERT[n] ^ flip]) + CERT[n + 1:])
            assert cn is None or (cn.isprintable() and cn.isascii() and 0 < len(cn) <= SUBJECT_MAX), (n, flip, cn)


def test_no_key_entry_without_the_images_certificate(system, esp, monkeypatch):
    """Fail closed: without the image's certificate the text could not say which key is right, and the key file was not written
    by this image. Then the block has no key entry and no fallback; the General entries stay."""
    (system[1] / "ostree/deploy/default/deploy" / f"{COMMIT0}.0" / "usr/etc/pki/akmods/certs/akmods-ublue.der").unlink()
    (esp / KEY_FILE).write_bytes(OTHER_CERT)                     # somebody else's file
    res = regen(system)
    cfg = (system[0] / "grub2" / "custom.cfg").read_text()
    assert [i for i, _ in be.block_entry_ids(cfg)] == ["tgos-general-0", "tgos-general-1"]
    assert "fallback" not in cfg and "mmx64.efi" not in cfg
    assert any(n.startswith("no key entry in the boot menu: no usable certificate") for n in res.notes)
    assert res.key_file["state"] == "failed" and (esp / KEY_FILE).read_bytes() == OTHER_CERT


def test_the_guide_names_the_key_that_the_image_writes():
    """The guide is read on another device, so it is what a person can trust when the EFI partition was changed. Its two places
    (§2 step 5 "Without the password", §7.2) must name what MokManager shows for the image's certificate, and say how to say no."""
    guide = (REPO / "docs" / "install-and-recovery.md").read_text()
    step5 = guide[guide.index("**Without the password (since 0.1.8):**"):guide.index("**The first screen says \"Reset MOK\"")]
    s72 = guide[guide.index("### 7.2 "):guide.index("### 7.3 ")]
    for part in (step5, s72):
        flat = " ".join(part.split())
        assert "**View key 0**" in flat and f"`{UB_CN}`" in flat and UB_ROW1 in flat and UB_ROW2 in flat, flat
        assert "**No** (not Esc: there Esc counts as yes), then **Continue boot**" in flat
        assert flat.index("**View key 0**") < flat.index("**Continue**, **Yes** and **Reboot**")
        assert "[UNTESTED]" not in flat[flat.index("**View key 0**"):flat.index("**Continue**, **Yes** and **Reboot**")] and "evidence/fixes/real-pc/menu/FIXES.md" in flat
    assert "**[VERIFIED, virtual]** ([record](../evidence/fixes/real-pc/menu/README.md))" in s72
    assert (be.certificate_subject_cn(CERT), *be.mokmanager_fingerprint(CERT)) == ("ublue kernel", UB_ROW1, UB_ROW2)


@pytest.mark.parametrize("env, gone, offered, fallback", [
    ({"lockdown": "y", "fw_path": "ESP/EFI/fedora"}, None, "yes", KEY_ID),
    ({"lockdown": "y", "cmdpath": "ESP/EFI/fedora"}, None, "yes", KEY_ID),                  # upstream GRUB's name for it
    ({"lockdown": "y", "fw_path": "ESP/EFI/fedora", "fallback": "1"}, None, "yes", f"1 {KEY_ID}"),    # greenboot's: that first (KI-251)
    ({"lockdown": "y", "fw_path": "ESP/EFI/fedora", "fallback": "Windows Boot Manager"}, None, "yes", "Windows Boot Manager"),    # somebody's own stays
    ({"fw_path": "ESP/EFI/fedora"}, None, "no", ""),                                        # Secure Boot off
    ({"fw_path": "ESP/EFI/fedora", "fallback": "1"}, None, "no", "1"),
    ({"lockdown": "y", "fw_path": "ESP/EFI/fedora", "fallback": "1"}, KEY_FILE, "no", "1"),
    ({"lockdown": "y", "fw_path": "ESP/EFI/fedora"}, KEY_FILE, "no", ""),
    ({"lockdown": "y", "fw_path": "ESP/EFI/fedora"}, "EFI/fedora/mmx64.efi", "no", ""),
    ({"lockdown": "y"}, None, "no", ""),                                                    # GRUB's folder is not known
])
def test_key_entry_and_fallback_only_where_they_help(system, esp, env, gone, offered, fallback):
    regen(system)
    if gone:
        (esp / gone).unlink()
    env = {k: v.replace("ESP", str(esp)) for k, v in env.items()}
    assert in_bash(system, 'echo "$offered,$fallback"', **env).strip() == f"{offered},{fallback}"


@pytest.mark.parametrize("sleeps, fails, expected", [
    ("0 0", "", ["sleep 1", "sleep 3600"]),                                                 # nobody there: menu again
    ("0 1 0", "", ["sleep 1", "sleep 3600", "sleep 1", "chainloader", "boot", "reboot"]),
    ("0 1 1 1 0", "", ["sleep 1", "sleep 3600", "sleep 1", "sleep 1", "sleep 1", "chainloader", "boot", "reboot"]),  # impatient fingers
    ("0 1 0", "chainloader", ["sleep 1", "sleep 3600", "sleep 1", "chainloader"]),          # the error stays readable
    ("0 1 0", "boot", ["sleep 1", "sleep 3600", "sleep 1", "chainloader", "boot"]),
    # prover's F2: Esc twice at "Press any key to continue", or once during "Falling back": the keys still wait when the entry
    # starts. They are used up first, so the text stays until somebody presses Esc again (here: nobody, so the menu comes back).
    ("1 1 0 0", "", ["sleep 1", "sleep 1", "sleep 1", "sleep 3600"]),
    ("1 0 1 0", "", ["sleep 1", "sleep 1", "sleep 3600", "sleep 1", "chainloader", "boot", "reboot"]),
])
def test_key_entry_waits_for_esc_and_ends_in_a_restart(system, esp, sleeps, fails, expected):
    """GRUB's `sleep --interruptible` returns 1 when Esc was pressed. MokManager comes back when nothing was changed in it:
    such a start has measured another program after GRUB and must not go on to TGOS. Keys pressed before the text was on the
    screen do not count (`until sleep --interruptible 1` first)."""
    regen(system)
    tail = f"""
        results=({sleeps}); fails="{fails}"; log() {{ echo "@$*"; [ "${{1}}" != "$fails" ]; }}
        sleep() {{ [ "$1" = --interruptible ] || exit 3; echo "@sleep $2"; local r=${{results[0]}}; results=("${{results[@]:1}}"); return $r; }}
        chainloader() {{ [ "$1" = "{esp}/EFI/fedora/mmx64.efi" ] || exit 4; log chainloader; }}; boot() {{ log boot; }}; reboot() {{ log reboot; }}
        tgos_enroll_key"""
    out = in_bash(system, tail, lockdown="y", fw_path=f"{esp}/EFI/fedora")
    assert re.findall(r"@(.*)", out) == expected


# --- the key file on the EFI partition -----------------------------------------------------------------------------------
def test_key_file_is_written_once_kept_equal_and_nothing_else_is_touched(system, esp):
    boot, sysroot, root = system
    before = tree(esp)
    res = regen(system)
    f = esp / KEY_FILE
    assert f.is_file() and f.read_bytes() == CERT and res.key_file["state"] == "written"
    assert tree(esp) == {**before, KEY_FILE: CERT}
    st = f.stat()
    assert regen(system).key_file["state"] == "current"
    assert (f.stat().st_ino, f.stat().st_mtime_ns) == (st.st_ino, st.st_mtime_ns)          # equal: not written again
    f.write_bytes(CERT[:-1])
    assert regen(system).key_file["state"] == "written" and tree(esp) == {**before, KEY_FILE: CERT}
    # an update whose kernel is signed with another key was finalized: the next start needs that one, not the running image's
    put_cert(root, CERT, "etc")
    add_deployment(sysroot, "e5" * 32, "f6" * 32, PROTECTED)
    put_cert(sysroot / "ostree/deploy/default/deploy" / f"{'f6' * 32}.0", OTHER_CERT)
    (boot / "loader.1" / "entries" / "ostree-3.conf").write_text(
        bls("TGOS 45.20261210-tgos.0.1.8 (ostree:0)", "3", "e5" * 32, KVER0,
            f"{BASE_OPTS} ostree=/ostree/boot.1/default/{'e5' * 32}/0 " + " ".join(PROTECTED)))
    regen(system)
    assert f.read_bytes() == OTHER_CERT


def test_key_file_comes_from_the_image_before_etc_and_must_be_a_certificate(system, esp):
    _, sysroot, root = system
    dep = sysroot / "ostree/deploy/default/deploy" / f"{COMMIT0}.0"
    put_cert(dep, OTHER_CERT, "etc")                           # changed on this PC: not the key of the image's kernel
    regen(system)
    assert (esp / KEY_FILE).read_bytes() == CERT
    put_cert(dep, b"-----BEGIN CERTIFICATE-----\n")            # MokManager refuses it ("Not a DER encoding X509 certificate")
    regen(system)
    assert (esp / KEY_FILE).read_bytes() == OTHER_CERT          # then /etc, as before ostree moved it
    put_cert(dep, b"", "etc")
    put_cert(root, CERT, "etc")                                # then the running system
    regen(system)
    assert (esp / KEY_FILE).read_bytes() == CERT


def _no_partition(system, esp, monkeypatch):
    monkeypatch.setattr(os.path, "ismount", lambda p: False)


def _read_only(system, esp, monkeypatch):
    real = be.is_readonly
    monkeypatch.setattr(be, "is_readonly", lambda p: Path(p) == esp or real(p))


def _full(system, esp, monkeypatch):
    real = os.fsync

    def fsync(fd):
        if KEY_FILE.split(".")[0] in os.readlink(f"/proc/self/fd/{fd}"):
            raise OSError(errno.ENOSPC, "No space left on device")
        real(fd)
    monkeypatch.setattr(os, "fsync", fsync)


def _damaged(system, esp, monkeypatch):
    real_open, real_read_bytes = os.open, Path.read_bytes

    def damaged(path, *args, **kw):                            # the directory entry of the key file cannot be read
        if str(path).endswith(KEY_FILE):
            raise OSError(errno.EIO, "Input/output error")
        return real_open(path, *args, **kw)

    def read_bytes(self):                                      # the same for the code of 0.1.8 before the provers
        if self.name == KEY_FILE:
            raise OSError(errno.EIO, "Input/output error")
        return real_read_bytes(self)
    monkeypatch.setattr(os, "open", damaged)
    monkeypatch.setattr(Path, "read_bytes", read_bytes)


def _no_certificate(system, esp, monkeypatch):
    (system[1] / "ostree/deploy/default/deploy" / f"{COMMIT0}.0" / "usr/etc/pki/akmods/certs/akmods-ublue.der").unlink()
    real = be._key_roots                                       # nor has the running system: "/" has one where the tests run on TGOS itself
    monkeypatch.setattr(be, "_key_roots", lambda deps, running_root: real(deps, system[2]))


@pytest.mark.parametrize("older", [False, True], ids=["no file yet", "an older file"])
@pytest.mark.parametrize("trouble, says", [
    (_no_partition, ""),                                       # a PC without one (BIOS): not worth a line at every start
    (_read_only, "read-only"), (_full, "No space left"), (_damaged, "Input/output error"),
    (_no_certificate, "no usable certificate")], ids=lambda v: getattr(v, "__name__", " ").strip("_"))
def test_a_key_file_that_cannot_be_written_never_fails_the_service(system, esp, monkeypatch, capsys, trouble, says, older):
    """The units run `tgos bootentries regenerate --quiet`: exit 0, General entries written, the journal says why, and the
    EFI partition is exactly as it was (no half-written or temporary file next to Windows' own). Only a full partition with a
    different old file loses that file: a wrong key file is worse than none (prover's F3)."""
    boot, sysroot, _ = system
    if older:
        (esp / KEY_FILE).write_bytes(OTHER_CERT)
    before = tree(esp)
    trouble(system, esp, monkeypatch)
    monkeypatch.setattr(be.os, "geteuid", lambda: 0)
    assert be.main(["regenerate", "--quiet", "--boot", str(boot), "--sysroot", str(sysroot)]) == 0
    out = capsys.readouterr().out
    assert "tgos-general-0 <-" in out and (f"{esp / KEY_FILE}: NOT WRITTEN" in out) == bool(says) and says in out, out
    monkeypatch.undo()
    if trouble is _full and older:
        assert "the different old file was removed" in out
        before.pop(KEY_FILE)
    assert tree(esp) == before
    assert "--id tgos-general-0 " in (boot / "grub2" / "custom.cfg").read_text()


def test_key_file_in_the_journal_status_and_dry_run(system, esp, monkeypatch, capsys):
    boot, sysroot, root = system
    where = ["--boot", str(boot), "--sysroot", str(sysroot)]
    monkeypatch.setattr(be.os, "geteuid", lambda: 0)
    assert be.main(["regenerate", "--dry-run", *where]) == 0 and not (esp / KEY_FILE).exists()
    assert f"{esp / KEY_FILE}: MISSING" in capsys.readouterr().err
    assert be.main(["regenerate", "--quiet", *where]) == 0
    assert f"{esp / KEY_FILE}: written" in capsys.readouterr().out
    assert be.main(["regenerate", "--quiet", *where]) == 0 and capsys.readouterr().out == ""    # nothing to say
    assert be.main(["status", *where]) == 0
    out = capsys.readouterr().out
    assert f"  {KEY_ID}: " in out and f"{esp / KEY_FILE}: up to date" in out
    # a missing or other file is not a stale block, and the General entries stay the only General entries; but `status` exits 1
    # for it, so that the release test sees it (prover's F3: "nobody notices")
    (esp / KEY_FILE).write_bytes(OTHER_CERT)
    assert be.main(["status", *where]) == 1
    assert f"{esp / KEY_FILE}: DIFFERENT from the image's key - 'sudo tgos bootentries regenerate' writes it" in capsys.readouterr().out
    st = be.status(boot, sysroot, root)
    assert [e["id"] for e in st["general_entries"]] == ["tgos-general-0", "tgos-general-1"]
    assert st["key_entry"] and st["key_file"]["state"] == "different" and st["up_to_date"]
    assert (esp / KEY_FILE).read_bytes() == OTHER_CERT
    assert be.main(["regenerate", "--json", *where]) == 0
    assert json.loads(capsys.readouterr().out)["key_file"]["state"] == "written"


# --- prover's F3 and F4: what lies at the file's names, a full partition, and runs at the same time -----------------------------
def test_status_exit_code_follows_the_key_file(system, esp, monkeypatch, capsys):
    """Exit 1 for a key file that is missing, different or unusable; 0 when it is right, when there is no EFI partition, and when
    this user cannot read it. The units never run `status`, so a start never fails for it."""
    boot, sysroot, _ = system
    where = ["--boot", str(boot), "--sysroot", str(sysroot)]
    regen(system)
    assert be.main(["status", *where]) == 0
    (esp / KEY_FILE).unlink()
    assert be.main(["status", *where]) == 1 and f"{esp / KEY_FILE}: MISSING - " in capsys.readouterr().out
    (esp / KEY_FILE).mkdir()
    assert be.main(["status", *where]) == 1 and "UNUSABLE" in capsys.readouterr().out
    (esp / KEY_FILE).rmdir()
    monkeypatch.setattr(os.path, "ismount", lambda p: False)
    assert be.main(["status", *where]) == 0
    for unit in ("tgos-bootentries.service", "tgos-bootentries-finalize.service"):
        text = (REPO / "image/files/usr/lib/systemd/system" / unit).read_text()
        assert "bootentries status" not in text and "bootentries regenerate --quiet" in text


def test_nothing_at_the_temporary_names_is_followed_or_used(system, esp, tmp_path):
    """A link at the temporary name made the first 0.1.8 code write the certificate into the file it pointed to and then rename
    the link itself to the key file's name; a directory there stopped every later write (prover's logs/keyfile-cases.txt)."""
    victim = tmp_path / "victim.txt"
    victim.write_bytes(b"precious data\n")
    (esp / KEY_FILE).write_bytes(OTHER_CERT)
    os.symlink(victim, esp / "TGOS-KERNEL-KEY.tmp")
    os.symlink(victim, esp / ".TGOS-KERNEL-KEY.left.tmp")
    (esp / ".TGOS-KERNEL-KEY.dir.tmp").mkdir()
    (esp / ".TGOS-KERNEL-KEY.power-cut.tmp").write_bytes(CERT[:100])      # a run that a power cut stopped
    res = regen(system)
    assert res.key_file["state"] == "written" and victim.read_bytes() == b"precious data\n"
    f = esp / KEY_FILE
    assert stat.S_ISREG(f.lstat().st_mode) and f.read_bytes() == CERT
    assert sorted(p.name for p in esp.iterdir() if p.name.endswith(".tmp")) == [
        ".TGOS-KERNEL-KEY.dir.tmp", ".TGOS-KERNEL-KEY.left.tmp", "TGOS-KERNEL-KEY.tmp"]   # links and the folder stay as they were
    os.unlink(esp / "TGOS-KERNEL-KEY.tmp")
    (esp / "TGOS-KERNEL-KEY.tmp").mkdir()                     # a folder at the old fixed name: the next write still works
    f.write_bytes(OTHER_CERT)
    assert regen(system).key_file["state"] == "written" and f.read_bytes() == CERT


def test_a_full_partition_does_not_keep_a_foreign_key_file(system, esp, monkeypatch):
    """The partition is full and holds somebody else's key file: it is removed, and the image's certificate takes its place."""
    (esp / KEY_FILE).write_bytes(OTHER_CERT)
    real = os.fsync

    def fsync(fd):                                             # no room for a second copy while the old file takes its place
        if KEY_FILE.split(".")[0] in os.readlink(f"/proc/self/fd/{fd}") and (esp / KEY_FILE).exists():
            raise OSError(errno.ENOSPC, "No space left on device")
        real(fd)
    monkeypatch.setattr(os, "fsync", fsync)
    res = regen(system)
    assert res.key_file["state"] == "written" and "removed first" in res.key_file["note"]
    assert (esp / KEY_FILE).read_bytes() == CERT and not [p for p in esp.iterdir() if p.name.endswith(".tmp")]


@pytest.mark.parametrize("make", ["fifo", "link", "folder"])
def test_something_else_at_the_key_files_name_is_reported_at_once(system, esp, tmp_path, capsys, make):
    """A FIFO there blocked every run for good (the units then for their 2 minutes, `tgos mode` and `status` without end); a link was
    followed. Now nothing but a regular file is read, nothing waits, and `status` exits 1."""
    f, victim = esp / KEY_FILE, tmp_path / "victim.der"
    victim.write_bytes(OTHER_CERT)
    {"fifo": lambda: os.mkfifo(f), "link": lambda: os.symlink(victim, f), "folder": f.mkdir}[make]()
    out: list = []
    t = threading.Thread(target=lambda: out.append(be.sync_key_file(system[0], be._key_roots(
        be.classify_deployments(be.read_entries(system[0])[1], system[1]), system[2]))), daemon=True)
    try:
        t.start()
        t.join(5)
        assert not t.is_alive(), "sync_key_file still waits after 5 s"
    finally:
        if make == "fifo" and t.is_alive():                    # let the old code's open() return, so that no thread is left
            os.close(os.open(f, os.O_WRONLY | os.O_NONBLOCK))
            t.join(5)
    assert out[0]["state"] == "failed" and ("not a regular file" in out[0]["note"] or "symbolic link" in out[0]["note"]), out
    kind = {"fifo": stat.S_ISFIFO, "link": stat.S_ISLNK, "folder": stat.S_ISDIR}[make]
    assert victim.read_bytes() == OTHER_CERT and kind(f.lstat().st_mode)          # left as it was, and not followed
    assert be.main(["status", "--boot", str(system[0]), "--sysroot", str(system[1])]) == 1
    assert f"{f}: UNUSABLE" in capsys.readouterr().out


def test_runs_at_the_same_time_never_show_a_wrong_key_file(system, esp):
    """Prover's F4: three runs at once (the units, `tgos mode general`, a run by hand) and one that deletes the file, for 1.5 s.
    The first 0.1.8 code showed an empty key file under its final name 347 times in 20 s and failed 2524 runs. Now the runs take
    turns (flock), and a reader sees the certificate or no file, never anything else."""
    boot, sysroot, root = system
    roots = be._key_roots(be.classify_deployments(be.read_entries(boot)[1], sysroot), root)
    f, stop, seen, bad, lock = esp / KEY_FILE, time.monotonic() + 1.5, {}, [], threading.Lock()

    def reader():
        while time.monotonic() < stop:
            try:
                data = f.read_bytes()
            except FileNotFoundError:
                data = None
            key = "absent" if data is None else "CERT" if data == CERT else f"other, {len(data)} bytes"
            with lock:
                seen[key] = seen.get(key, 0) + 1

    def deleter():
        while time.monotonic() < stop:
            with contextlib.suppress(FileNotFoundError):
                f.unlink()
            time.sleep(0.001)

    def runner():
        while time.monotonic() < stop:
            r = be.sync_key_file(boot, roots)
            if r["state"] not in ("written", "current"):
                with lock:
                    bad.append(r)
    threads = [threading.Thread(target=t) for t in (reader, deleter, runner, runner, runner)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert set(seen) <= {"absent", "CERT"} and seen.get("CERT"), seen
    assert bad == [], (len(bad), bad[:2])
    assert be.sync_key_file(boot, roots)["state"] in ("written", "current") and f.read_bytes() == CERT
    assert not [p.name for p in esp.iterdir() if p.name.endswith(".tmp")]


def test_key_file_stays_when_the_block_goes(system, esp, monkeypatch):
    """After `bootc switch` to stock Bazzite or `tgos bootentries remove`: a public certificate, and Bazzite's kernel is
    signed with the same key. Without a TGOS block nothing is written either."""
    boot, sysroot, _ = system
    regen(system)
    (esp / KEY_FILE).write_bytes(OTHER_CERT)
    leave_tgos(system)
    res = regen(system)
    assert res.block_removed and res.key_file is None and (esp / KEY_FILE).read_bytes() == OTHER_CERT
    monkeypatch.setattr(be, "is_readonly", lambda p: False)
    be.remove(boot)
    assert (esp / KEY_FILE).read_bytes() == OTHER_CERT


@pytest.mark.parametrize("unit", ["tgos-bootentries.service", "tgos-bootentries-finalize.service"])
def test_units_wait_for_the_efi_partition_but_do_not_need_it(unit):
    """At shutdown only this keeps /boot/efi mounted until the unit has run; Requires would stop the unit on a PC whose EFI
    partition cannot be mounted, and the General entries with it."""
    text = (Path(__file__).resolve().parents[1] / "image/files/usr/lib/systemd/system" / unit).read_text()
    keys = dict(line.split("=", 1) for line in text.splitlines() if "MountsFor=" in line and not line.startswith("#"))
    assert keys["WantsMountsFor"].split() == ["/boot/efi"] and sorted(keys["RequiresMountsFor"].split()) == ["/boot", "/sysroot"]


# --- what GRUB measures --------------------------------------------------------------------------------------------------
def grub_measures(part: list[str], **env) -> list[str]:
    """What GRUB puts into PCR 8 when it reads these lines and every condition is true, but for `[ -z X ]` and `[ X = Y ]`,
    which are worked out: each command as its words joined by single spaces, without quotes and with variables replaced; a menuentry with its
    body as it stands."""
    out, n, true = [], 0, [True]
    while n < len(part):
        line = part[n].strip()
        if line.startswith("menuentry "):
            end = part.index("}", n)
            out.append(" ".join(shlex.split(line[:-1])) + " " + "\n".join(["{", *part[n + 1:end], "}"]))
            n = end
        elif line == "fi":
            true.pop()
        elif line.startswith("elif ") and true[-1]:
            true[-1] = None                                      # the branch before it ran: nothing more of this `if` does
        elif line and not line.startswith("#") and (all(true) or line.startswith("elif ") and true[-1] is False and all(true[:-1])):
            test = re.match(r"(el)?if (.*); then$", line)
            words = [re.sub(r"\$\{(\w+)\}", lambda m: env.get(m.group(1), ""), w) for w in shlex.split(test[2] if test else line)]
            out.append(" ".join(words))
            if test:
                true[len(true) - bool(test[1]):] = [words[2] == "" if words[1] == "-z" else len(words) != 5 or words[1] == words[3]]
        n += 1
    return out


GRUB_ENV = {"lockdown": "y", "fw_path": "(hd0,gpt2)/EFI/fedora"}


def test_what_the_key_entry_adds_to_pcr8(system):
    """Four events on an ordinary boot, none of which opens a file."""
    regen(system)
    test, entry, empty, fallback = grub_measures(key_part(system), **GRUB_ENV)
    assert test == ("[ y = y -a -f (hd0,gpt2)/EFI/fedora/mmx64.efi -a -f "
                    f"(hd0,gpt2)/EFI/fedora/../../{KEY_FILE} ]")
    assert entry.startswith("menuentry TGOS does not start: bad shim signature? ") and f" --id {KEY_ID} {{\n\techo '" in entry
    assert entry.endswith("\n}") and (empty, fallback) == ("[ -z  ]", f"set fallback={KEY_ID}")
    # the first starts of an update: greenboot's fallback stands in GRUB's environment (KI-251)
    assert grub_measures(key_part(system), **GRUB_ENV, fallback="1") == [test, entry, "[ -z 1 ]", "[ 1 = 1 ]", f"set fallback=1 {KEY_ID}"]


def test_the_model_of_pcr8_is_what_grub_measured_in_0_1_8(system):
    """The genuine 0.1.8 Protected Gaming Mode boot (tests/vectors/tgos-0.1.8-protected, the release run's VM; the key
    entry's code is the same on dev) holds exactly the four lines that grub_measures predicts, one after the other, after
    the last General entry and before the default entry's own commands. The tests above that add these lines to the 0.1.1
    log therefore measure what Fedora's GRUB 2.12-83 really measures (VIRTUAL). It does not show that GRUB honours
    `set fallback=` (KI-46)."""
    from tgos.eventlog import tcg

    regen(system)
    model = ["grub_cmd: " + line for line in grub_measures(key_part(system), **GRUB_ENV)]
    log = tcg.parse((REPO / "tests/vectors/tgos-0.1.8-protected/eventlog.bin").read_bytes())
    pcr8 = [e.data.removesuffix(b"\x00").decode() for e in log.by_pcr(8)]
    assert model[0] in pcr8, "the key entry changed after 0.1.8: compare it with a newer genuine boot (VIRTUAL) instead"
    at = pcr8.index(model[0])
    assert pcr8[at:at + len(model)] == model and len(model) == 4
    assert pcr8[at - 1].startswith("grub_cmd: menuentry TGOS (Bazzite-based) (ostree:1) - General (developer) mode ")
    assert pcr8[at + len(model)] == "grub_cmd: load_video"
    assert sum(line.startswith("grub_cmd: menuentry TGOS does not start") for line in pcr8) == 1


@pytest.fixture(scope="module")
def vfy(tmp_path_factory):
    import test_ima_seal as S
    from tgos.tpm import ekcert
    from tgos.verifier.service import Verifier

    work = tmp_path_factory.mktemp("bootentries")
    tpm, trust = S.SimTPM(work), ekcert.TrustStore()
    trust.add_file(tpm.ca_path, "virtual", label="tgos-test-anchor")
    return tpm, Verifier(trust, S.WK, work / "state")


def boot_log(vm: str, commands: list[str], pcr4: list[bytes] = ()) -> bytes:
    """The genuine boot `vm` with more GRUB commands at the end of custom.cfg, where the key entry's part stands."""
    import test_ima_seal as S
    from tgos.eventlog import tcg

    raw = S.raw_log(vm)
    last = max(e.index for e in tcg.parse(raw).by_pcr(8) if e.text().startswith("grub_cmd: menuentry "))
    new = b"".join(S.tcg_event(8, tcg.EV_IPL, b"grub_cmd: " + c.encode() + b"\x00", c.encode()) for c in commands)
    return S.rewrite(raw, insert_before={last + 1: new + b"".join(pcr4)})


@pytest.mark.parametrize("vm, state", [("tgos-dev-protected", "met_on_virtual_tpm"), ("tgos-dev-general", "not_met")])
def test_the_new_lines_change_no_verdict(system, vfy, vm, state):
    """The genuine TGOS boots with the new lines measured (Secure Boot on and off): the REAL Verifier gives every check the
    result it gives the genuine log."""
    import test_bootpath_r4 as B
    import test_ima_seal as S

    regen(system)
    lines = grub_measures(key_part(system), **GRUB_ENV)
    control = B.honest(vfy, vm, S.raw_log(vm))
    assert B.verdict(control)["state"] == state
    pending = grub_measures(key_part(system), **GRUB_ENV, fallback="1")        # the first starts of an update (KI-251)
    assert pending != lines
    for new in (lines, lines[:1], pending):                      # offered; not offered: only the test itself is measured
        log = boot_log(vm, new)
        assert len(log) > len(S.raw_log(vm)) and not B.interp(log).anomalies
        res = B.honest(vfy, vm, log)
        assert B.same_verdict(res, control)
        assert {c["id"]: c["status"] for c in res["checks"]} == {c["id"]: c["status"] for c in control["checks"]}


def test_a_boot_that_ran_the_key_entry_is_still_refused(system, vfy):
    """The policy stays as strict as it was: GRUB started another program (PCR 8: chainloader, PCR 4: MokManager after GRUB).
    The entry ends in a restart, so no honest PC gets here."""
    import test_bootpath_r4 as B

    regen(system)
    lines = grub_measures(key_part(system), **GRUB_ENV)
    ran = lines + ["sleep --interruptible 1", "sleep --interruptible 3600", "sleep --interruptible 1",
                   "chainloader (hd0,gpt2)/EFI/fedora/mmx64.efi"]
    mokmanager = B.app(B.image_event("\\EFI\\fedora\\mmx64.efi"), B.MM)
    for commands, pcr4 in ((ran, [mokmanager]), (ran, []), (lines, [mokmanager])):
        assert B.verdict(B.honest(vfy, "tgos-dev-protected", boot_log("tgos-dev-protected", commands, pcr4)))["state"] == "not_met"
