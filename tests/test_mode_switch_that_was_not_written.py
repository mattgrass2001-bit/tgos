"""tgos mode: when GRUB's environment block cannot be written, the switch is an error and never "next boot: ...".

The code does this; the line that passes the error on (`raise` at the end of mode.write_grubenv) could be taken out without a test noticing. `tgos mode protected` then said that the
waiting start in General mode was cleared, while GRUB would still have started General mode."""
from __future__ import annotations

import errno
import os
from pathlib import Path

import pytest

from tgos import mode as md

from test_bootentries import system  # noqa: F401


@pytest.mark.parametrize("refused", [None, errno.EIO, errno.ENOSPC], ids=["control-it-is-written", "the-disk-does-not-write", "the-disk-is-full"])
@pytest.mark.parametrize("target, before, after, says", [
    ("protected", {"next_entry": "tgos-general-0", "boot_success": "1"}, {"boot_success": "1"}, "pending one-shot selection cleared"),
    ("general", {"boot_success": "1"}, {"boot_success": "1", "next_entry": "tgos-general-0"}, "next boot (once): tgos-general-0")])
def test_a_choice_that_was_not_written_is_an_error(system, monkeypatch, capsys, target, before, after, says, refused):  # noqa: F811
    """A full /boot has no room for a new file; the block that is there still takes the choice, since it keeps its size (D-460). Any other error is one."""
    boot, sysroot, _ = system
    block = boot / "grub2" / "grubenv"
    block.write_bytes(md.render_grubenv(before))
    replace, stopped = os.replace, []

    def replace_or_not(src, dst, **kwargs):
        if refused and Path(dst) == block:                                      # only GRUB's block: the entries of General mode are written as ever
            stopped.append(dst)
            raise OSError(refused, os.strerror(refused))
        return replace(src, dst, **kwargs)
    monkeypatch.setattr(md.os, "replace", replace_or_not)
    monkeypatch.setattr(md.os, "geteuid", lambda: 0)
    rc = md.main([target, "--boot", str(boot), "--sysroot", str(sysroot)])
    out, err = capsys.readouterr()
    fails = refused == errno.EIO
    assert len(stopped) == bool(refused)                                         # the write was tried, and nothing earlier refused
    assert md.read_grubenv(block) == (before if fails else after) and block.stat().st_size == 1024
    assert (rc, says in out, "Input/output error" in err) == ((1, False, True) if fails else (0, True, False)), out + err
    assert [p.name for p in block.parent.glob(".grubenv.tgos-*")] == []


@pytest.mark.parametrize("chosen, left", [("tgos-general-0", None), ("auto-windows", "auto-windows")], ids=["control-tgos-own", "of-another-system"])
def test_the_start_in_general_mode_takes_back_only_its_own_choice(system, tmp_path, chosen, left):  # noqa: F811
    """boot_sync clears a choice of General mode that GRUB could not clear. What a person chose for another system stays."""
    boot, _, _ = system
    block, cmdline = boot / "grub2" / "grubenv", tmp_path / "cmdline"
    block.write_bytes(md.render_grubenv({"next_entry": chosen, "boot_success": "1"}))
    cmdline.write_text("root=x tgos.mode=general\n")
    assert bool(md.boot_sync(boot, cmdline, remount=lambda p: None)) is (left is None)
    assert md.read_grubenv(block) == {"boot_success": "1", **({"next_entry": left} if left else {})}
