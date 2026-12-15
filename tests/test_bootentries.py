"""tgos.bootentries: General (developer) mode GRUB entries derived from ostree BLS entries (D-003)."""
from __future__ import annotations

import os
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
KVER0 = "7.3.5-ogc3.1.fc45.x86_64"
KVER1 = "7.3.2-ogc1.1.fc45.x86_64"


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
    (e.g. stock Bazzite); otherwise the deployment ships /usr/lib/bootc/kargs.d/10-tgos-protected.toml."""
    dep = sysroot / "ostree" / "deploy" / stateroot / "deploy" / f"{commit}.{serial}"
    (dep / be.KARGS_DIR_REL).mkdir(parents=True, exist_ok=True)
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
    assert [i for i, _ in ids] == ["tgos-general-0", "tgos-general-1"]          # default first, rollback second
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
    assert cfg.count("\nmenuentry ") == 2 and cfg.count("\n}\n") == 2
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
    assert [i for i, _ in be.block_entry_ids(text)] == ["tgos-general-0", "tgos-general-1", "tgos-general-2"]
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
    assert [i for i, _ in be.block_entry_ids(cfg.read_text())] == ["tgos-general-0"]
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


def _gen_kargs(tmp_path, config_lines):
    """Run the image build's kargs.d generator (image/build/gen-kargs.py) against a fake /usr/lib/modules."""
    import subprocess
    import sys

    repo = Path(__file__).resolve().parents[1]
    kdir = tmp_path / "modules" / "7.3.5-ogc3.1.fc45.x86_64"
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


def test_generated_kargs_d_is_what_bootentries_strips(tmp_path):
    """gen-kargs.py output (the image's kargs.d file) parses with load_kargs_toml, carries every canonical
    parameter with @LSM@ resolved (bpf present, lockdown named), and a General entry built from it keeps none."""
    proc, out = _gen_kargs(tmp_path, OGC_CONFIG)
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
    broken.write_text(cfg.read_text().rsplit("}", 1)[0])           # drop the last closing brace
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
    assert [e["id"] for e in res.removed] == ["tgos-general-0", "tgos-general-1"]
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
    assert [e["id"] for e in res.removed] == ["tgos-general-0", "tgos-general-1"]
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
    starts = [n for n, line in enumerate(lines) if line.startswith("menuentry ")]
    assert len(starts) == 2
    for n, g in zip(starts, res.general):
        assert lines[n - 1] == f"if [ -f ($root){g['linux']} ]; then"
        close = lines.index("}", n)
        assert lines[close + 1] == "fi"
        assert lines[n + 4] == f"\tlinux ($root){g['linux']} {g['options']}"
    assert lines.count("fi") == 4                              # the two guards, the next_entry block and the menu time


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
    import json

    boot, _, _ = system
    regen(system)
    monkeypatch.setattr(be.os, "geteuid", lambda: 0)
    monkeypatch.setattr(be, "is_readonly", lambda p: False)
    assert be.main(["remove", "--json", "--boot", str(boot)]) == 0
    doc = json.loads(capsys.readouterr().out)
    assert doc["block_removed"] and [e["id"] for e in doc["removed"]] == ["tgos-general-0", "tgos-general-1"]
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
