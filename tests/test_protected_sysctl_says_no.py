"""tgos-protected-sysctl: "ok" only for values that are in force, and no file of another file system below /proc/sys (both could be taken out without a test noticing).

The second one had a test, which skips itself where binfmt_misc is not mounted: in every container, so also in the run of the unit tests on GitHub (.github/workflows/tests.yml allows
that skip). This one needs no mount."""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from test_image_runtime import dropin_lines, fake, load_sysctl_script, run_sysctl  # noqa: F401


@pytest.mark.parametrize("takes_it", [True, False], ids=["control-the-kernel-takes-it", "the-kernel-keeps-its-own"])
def test_a_measured_value_that_the_kernel_does_not_keep_is_an_error(fake, monkeypatch, takes_it):
    """The write goes through and reading the setting gives another value, as for a setting whose range the kernel narrows. The result has to be an error, or PM-2 and the journal call a
    value enforced that is not; and the drop-in must not carry it."""
    mod = load_sysctl_script()
    knob, write = (fake["proc_sys"] / "kernel/yama/ptrace_scope").resolve(), Path.write_text

    def kernel(path, text, *args, **kwargs):
        return len(text) if path == knob and not takes_it else write(path, text, *args, **kwargs)
    monkeypatch.setattr(Path, "write_text", kernel)
    rc, doc = run_sysctl(mod, fake)
    assert knob.read_text() == ("1\n" if takes_it else "0\n")
    assert (rc, doc["result"]) == ((0, "ok") if takes_it else (1, "error"))
    assert [(e["sysctl"], e["measured"], e["after"]) for e in doc["errors"]] == ([] if takes_it else [("kernel.yama.ptrace_scope", "1", "0")])
    assert ("-kernel.yama.ptrace_scope = 1" in dropin_lines(fake)) is takes_it


def test_a_file_of_another_file_system_below_the_folder_is_refused():
    """IMG-3, on any Linux: / with /proc mounted in it, in the place of /proc/sys with binfmt_misc mounted in it. Only a stat, nothing is written."""
    if os.stat("/").st_dev == os.stat("/proc/sys/kernel/ostype").st_dev:
        pytest.fail("/proc is no file system of its own here, so this test shows nothing")
    mod = load_sysctl_script()
    f, why = mod.target_for("proc/sys/kernel/ostype", Path("/"))
    assert f is None and "another file system" in why
    f, why = mod.target_for("usr", Path("/"))                                   # control: the same call for something on the same file system
    assert f == Path("/usr").resolve() and why == ""
