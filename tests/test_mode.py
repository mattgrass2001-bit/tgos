"""tgos.mode: Protected Gaming Mode (default) / General (developer) mode one-shot selection via GRUB next_entry."""
from __future__ import annotations

import json
import shutil
import subprocess

import pytest

from tgos import bootentries as be
from tgos import cli
from tgos import mode as md

from test_bootentries import system  # noqa: F401  (fixture: fake /boot + /sysroot + running root)


def _env_file(boot, env=None):
    p = boot / "grub2" / "grubenv"
    p.write_bytes(md.render_grubenv(env or {}))
    return p


def test_grubenv_roundtrip_format():
    env = {"saved_entry": "x", "boot_success": "1", "weird": "a\\b\nc"}
    data = md.render_grubenv(env)
    assert len(data) == 1024 and data.startswith(b"# GRUB Environment Block\n") and data.endswith(b"#")
    assert b"weird=a\\\\b\\\nc\n" in data                          # backslash and newline escaped like envblk.c
    assert md.parse_grubenv(data) == env
    with pytest.raises(md.ModeError):
        md.parse_grubenv(b"garbage")
    with pytest.raises(md.ModeError):
        md.render_grubenv({"x": "y" * 2000})


@pytest.mark.skipif(shutil.which("grub2-editenv") is None, reason="grub2-editenv not installed")
def test_grubenv_compatible_with_grub2_editenv(tmp_path):
    p = tmp_path / "grubenv"
    subprocess.run(["grub2-editenv", str(p), "create"], check=True)
    subprocess.run(["grub2-editenv", str(p), "set", "next_entry=tgos-general-0", "boot_success=0"], check=True)
    assert md.read_grubenv(p) == {"next_entry": "tgos-general-0", "boot_success": "0"}
    env = md.read_grubenv(p)
    del env["next_entry"]
    md.write_grubenv(p, env, remount=lambda q: q)
    out = subprocess.run(["grub2-editenv", str(p), "list"], check=True, capture_output=True, text=True).stdout
    assert out.strip() == "boot_success=0" and p.stat().st_size == 1024


def test_mode_from_cmdline():
    assert md.mode_from_cmdline("BOOT_IMAGE=(hd0,gpt2)/vmlinuz root=x tgos.mode=protected") == "protected"
    assert md.mode_from_cmdline("tgos.mode=protected foo tgos.mode=general") == "general"     # last one wins
    assert md.mode_from_cmdline("root=x quiet") == "unmarked"
    assert md.mode_from_cmdline("tgos.mode=bogus") == "unmarked"


def test_select_general_sets_one_shot_and_creates_entries(system):  # noqa: F811
    boot, sysroot, _ = system
    _env_file(boot, {"boot_success": "1"})
    out = md.select("general", boot, sysroot, remount=lambda p: pytest.fail("no remount"))
    assert md.read_grubenv(boot / "grub2" / "grubenv") == {"boot_success": "1", "next_entry": "tgos-general-0"}
    assert any("regenerated" in n for n in out["notes"])          # block was missing -> created on demand
    assert "tgos-general-0" in (boot / "grub2" / "custom.cfg").read_text()


def test_choosing_general_mode_keeps_what_was_written_while_the_entries_were_made(system, monkeypatch):  # noqa: F811
    """Fourth review of D-460: writing the entries can take many seconds on a slow disk. A count that `tgos-failed-updates` began in that time was overwritten with the words from before."""
    boot, sysroot, _ = system
    _env_file(boot, {"boot_success": "1"})
    real = be.regenerate

    def slowly(*args, **kw):
        done = real(*args, **kw)
        _env_file(boot, {"boot_success": "0", "boot_counter": "3"})
        return done
    monkeypatch.setattr(be, "regenerate", slowly)
    md.select("general", boot, sysroot)
    assert md.read_grubenv(boot / "grub2" / "grubenv") == {"boot_success": "0", "boot_counter": "3", "next_entry": "tgos-general-0"}


def test_select_protected_clears_pending_selection(system):  # noqa: F811
    boot, sysroot, _ = system
    _env_file(boot, {"next_entry": "tgos-general-0", "boot_success": "1"})
    out = md.select("protected", boot, sysroot, remount=lambda p: pytest.fail("no remount"))
    assert md.read_grubenv(boot / "grub2" / "grubenv") == {"boot_success": "1"}
    assert any("Protected Gaming Mode" in n for n in out["notes"]) and out["warning"] == ""


def test_choosing_general_and_changing_ones_mind_leaves_the_environment_as_it_was(system):  # noqa: F811
    """1.0 edge case 7.9, while GRUB counts the next starts (D-135, D-176): the count and greenboot's trigger stay."""
    boot, sysroot, _ = system
    before = {"boot_success": "0", "boot_counter": "4", "greenboot_next_deployment_id": "sha256:" + "a" * 64, "tgos_counted": "running:sha256:" + "a" * 64}
    env = _env_file(boot, before).read_bytes()
    for _ in range(2):
        md.select("general", boot, sysroot, remount=lambda p: pytest.fail("no remount"))
        assert md.read_grubenv(boot / "grub2" / "grubenv") == before | {"next_entry": "tgos-general-0"}
        md.select("protected", boot, sysroot, remount=lambda p: pytest.fail("no remount"))
    assert (boot / "grub2" / "grubenv").read_bytes() == env


def test_select_protected_warns_when_default_entry_unprotected(system):  # noqa: F811
    boot, sysroot, _ = system
    p = boot / "loader.1" / "entries" / "ostree-2.conf"
    p.write_text(p.read_text().replace(" tgos.mode=protected", ""))
    out = md.select("protected", boot, sysroot, remount=lambda q: q)
    assert "has lost its protection settings" in out["warning"] and not any("Protected Gaming Mode" in n for n in out["notes"])


def test_status_next_boot(system, tmp_path):  # noqa: F811
    boot, sysroot, root = system
    cmd = tmp_path / "cmdline"
    cmd.write_text("BOOT_IMAGE=(hd0,gpt2)/ostree/x/vmlinuz rw tgos.mode=protected\n")
    _env_file(boot)
    st = md.status(boot, sysroot, cmd, root)
    assert st["current_mode"] == "protected"
    assert st["next_boot"] == {"mode": "protected", "entry": "default", "note": ""}
    assert not st["general_entries_up_to_date"]
    md.select("general", boot, sysroot, remount=lambda p: p)
    st = md.status(boot, sysroot, cmd, root)
    assert st["next_boot"]["mode"] == "general" and st["next_boot"]["entry"] == "tgos-general-0"
    assert st["general_entries_up_to_date"] and len(st["general_entries"]) == 2
    _env_file(boot, {"next_entry": "tgos-general-7"})
    st = md.status(boot, sysroot, cmd, root)
    assert st["next_boot"] == {"mode": "protected", "entry": "default",
                               "note": "General mode was chosen, but its entry in the boot menu is gone, so the PC starts as usual"}
    _env_file(boot, {"next_entry": "1"})
    assert md.status(boot, sysroot, cmd, root)["next_boot"]["mode"] == "unknown"


def test_a_chosen_entry_that_is_gone_promises_no_protection_that_the_default_entry_lacks(system, tmp_path):  # noqa: F811
    """GRUB starts the default entry then, and that one can have lost its protection settings (review of E-760)."""
    boot, sysroot, root = system
    cmd = tmp_path / "cmdline"
    cmd.write_text("rw tgos.mode=protected\n")
    p = boot / "loader.1" / "entries" / "ostree-2.conf"
    p.write_text(p.read_text().replace(" tgos.mode=protected", ""))
    _env_file(boot, {"next_entry": "tgos-general-7"})
    now = md.status(boot, sysroot, cmd, root)["next_boot"]
    assert now["mode"] == "unmarked" and now["entry"] == "default" and "ujust tgos-restore-parameters" in now["note"]


def test_boot_sync_clears_consumed_one_shot(system, tmp_path):  # noqa: F811
    boot, _, _ = system
    cmd = tmp_path / "cmdline"
    env = _env_file(boot, {"next_entry": "tgos-general-0"})
    cmd.write_text("root=x tgos.mode=protected")
    assert md.boot_sync(boot, cmd, remount=lambda p: p) == []        # protected boot: leave the request alone
    assert md.read_grubenv(env) == {"next_entry": "tgos-general-0"}
    cmd.write_text("root=x tgos.mode=general")
    assert md.boot_sync(boot, cmd, remount=lambda p: p)
    assert md.read_grubenv(env) == {}


def test_grubenv_symlink_target_is_updated(system, tmp_path):  # noqa: F811
    boot, sysroot, _ = system
    real = tmp_path / "efi" / "grubenv"
    real.parent.mkdir()
    real.write_bytes(md.render_grubenv({}))
    (boot / "grub2" / "grubenv").symlink_to(real)
    md.select("general", boot, sysroot, remount=lambda p: p)
    assert (boot / "grub2" / "grubenv").is_symlink()
    assert md.read_grubenv(real) == {"next_entry": "tgos-general-0"}


def test_cli_status_json_and_root_requirement(system, monkeypatch, capsys):  # noqa: F811
    boot, sysroot, _ = system
    _env_file(boot)
    rc = cli.main(["mode", "status", "--json", "--boot", str(boot), "--sysroot", str(sysroot)])
    st = json.loads(capsys.readouterr().out)
    assert rc == 0 and st["next_boot"]["entry"] == "default" and st["switch"]["polkit_action"] == "org.tgos.mode.switch"
    monkeypatch.setattr(md.os, "geteuid", lambda: 1000)
    rc = cli.main(["mode", "general", "--boot", str(boot), "--sysroot", str(sysroot)])
    assert rc == 2 and "pkexec /usr/libexec/tgos/tgos-mode general" in capsys.readouterr().err
    assert md.read_grubenv(boot / "grub2" / "grubenv") == {}


def test_cli_general_as_root_without_reboot(system, monkeypatch, capsys):  # noqa: F811
    boot, sysroot, _ = system
    _env_file(boot)
    monkeypatch.setattr(md.os, "geteuid", lambda: 0)
    monkeypatch.setattr(be, "is_readonly", lambda p: False)
    called = []
    monkeypatch.setattr(md.subprocess, "run", lambda *a, **k: called.append(a))
    assert md.main(["general"]  + ["--boot", str(boot), "--sysroot", str(sysroot)]) == 0
    assert md.read_grubenv(boot / "grub2" / "grubenv") == {"next_entry": "tgos-general-0"}
    assert [c for c in called if c[0][0] != "sync"] == []            # no reboot unless --reboot
    assert md.main(["protected", "--reboot", "--boot", str(boot), "--sysroot", str(sysroot)]) == 0
    assert [c for c in called if c[0][0] != "sync"] == [(["systemctl", "reboot"],)]
    assert md.read_grubenv(boot / "grub2" / "grubenv") == {}


def test_bootentries_cli_registered(system, capsys):  # noqa: F811
    boot, sysroot, _ = system
    rc = cli.main(["bootentries", "status", "--json", "--boot", str(boot), "--sysroot", str(sysroot)])
    st = json.loads(capsys.readouterr().out)
    assert rc == 1 and not st["block_present"]                       # stale -> non-zero, for monitoring



def test_status_for_a_non_root_user_on_a_root_only_grub_dir_says_so(tmp_path, monkeypatch):
    """M5 (tgos-iso): after an Anaconda installation /boot/grub2 is 0700. For a non-root caller the status must say the
    entries are root-only, never that they are missing or stale, and it must not raise on grubenv."""
    import tgos.bootentries as be_mod
    import tgos.mode as mode_mod
    boot = tmp_path / "boot"
    (boot / "grub2").mkdir(parents=True)
    (boot / "loader" / "entries").mkdir(parents=True)
    monkeypatch.setattr(be_mod, "readable_dir", lambda d: False)
    st = mode_mod.status(boot, tmp_path / "sysroot", cmdline_path=tmp_path / "missing-cmdline")
    assert st["root_only"] is True
    assert st["general_entries_up_to_date"] is None
    assert st["next_boot"]["mode"] == "unknown" and st["next_boot"]["note"] == "only shown to an administrator (sudo tgos mode status)"


def test_general_refused_when_the_default_deployment_is_not_tgos(system):  # noqa: F811
    """Round 4, L3: after `bootc switch` to stock Bazzite the default deployment is Bazzite, the rollback TGOS. Before
    round 4 `tgos mode general` selected tgos-general-0, a 'General mode' entry generated for the Bazzite deployment.
    Now there is no General entry while a non-TGOS deployment is the default: refused, grubenv unchanged."""
    from test_bootentries import leave_tgos
    boot, sysroot, _ = system
    _env_file(boot, {"boot_success": "1"})
    leave_tgos(system)
    with pytest.raises(md.ModeError, match=r"default deployment \(Bazzite \(ostree:0\)\): not a TGOS deployment") as exc:
        md.select("general", boot, sysroot, remount=lambda p: pytest.fail("no remount"))
    assert "bootc rollback" in str(exc.value)
    assert md.read_grubenv(boot / "grub2" / "grubenv") == {"boot_success": "1"}
    assert not (boot / "grub2" / "custom.cfg").exists()


def test_general_refused_when_no_deployment_is_tgos(system, monkeypatch, capsys):  # noqa: F811
    from test_bootentries import leave_tgos
    boot, sysroot, _ = system
    _env_file(boot)
    leave_tgos(system, rollback_is_tgos=False)
    with pytest.raises(md.ModeError, match="not a TGOS deployment"):
        md.select("general", boot, sysroot, remount=lambda p: p)
    assert md.read_grubenv(boot / "grub2" / "grubenv") == {}
    monkeypatch.setattr(md.os, "geteuid", lambda: 0)
    monkeypatch.setattr(be, "is_readonly", lambda p: False)
    assert md.main(["general", "--boot", str(boot), "--sysroot", str(sysroot)]) == 1
    assert "no General mode entry for the default deployment" in capsys.readouterr().err
