"""/usr/libexec/tgos/tgos-mode runs as root for a program that got an administrator's password, so it takes only its fixed words. `tgos mode` itself has options for tests, --boot, --sysroot and --boot-sync, which would let that program choose the folder that root writes to."""
from __future__ import annotations

import importlib.machinery
import importlib.util
import sys
import types
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "image/files/usr/libexec/tgos/tgos-mode"


@pytest.fixture
def helper(monkeypatch):
    """The real script, with a stand-in for `tgos mode` that only notes what reaches it."""
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    loader = importlib.machinery.SourceFileLoader("tgos_mode_helper", str(SCRIPT))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("tgos_mode_helper", loader))
    loader.exec_module(module)
    module.reached = []
    monkeypatch.setitem(sys.modules, "tgos.mode", types.SimpleNamespace(main=lambda argv: module.reached.append(list(argv)) or 0))
    return module


@pytest.mark.parametrize("line", ["", "status", "status --json", "protected", "protected --reboot", "general --reboot", "--reboot general", "general --reboot --json"])
def test_control_the_fixed_words_reach_tgos_mode_unchanged(helper, line):
    assert helper.main(line.split()) == 0 and helper.reached == [line.split()]


@pytest.mark.parametrize("line", ["general --boot=/tmp/x", "general --boot /tmp/x", "protected --sysroot=/tmp/x", "--boot-sync", "status --boot-syn", "general --rebootx", "general -h", "--",
                                  "general protected", "general general", "reboot", "/etc/passwd"])
def test_anything_else_is_refused_before_tgos_mode_is_even_loaded(helper, capsys, line):
    assert helper.main(line.split()) == 2 and helper.reached == []
    assert capsys.readouterr().err.startswith("usage: tgos-mode ")
