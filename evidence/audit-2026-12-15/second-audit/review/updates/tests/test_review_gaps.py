"""Tests for the three planted faults that the branch's tests miss (they pass on the branch, fail on the fault). TGOS_REPO as in
test_review_updates.py."""
from __future__ import annotations

import importlib.machinery
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(os.environ.get("TGOS_REPO", Path.cwd()))
sys.path.insert(0, str(Path(__file__).parent))
from test_review_updates import layout, run, SRC, NS, ANY  # noqa: E402


def polkit_root(tmp: Path) -> Path:
    root = tmp / "root"
    d = root / "usr/share/polkit-1/rules.d"
    d.mkdir(parents=True)
    shutil.copy(REPO / "image/files/usr/share/polkit-1/rules.d/49-tgos-rpm-ostree.rules", d)
    os.chmod(d / "49-tgos-rpm-ostree.rules", 0o644)
    return root


def test_gap_the_build_check_exits_1_when_it_finds_something(tmp_path):
    root = polkit_root(tmp_path)
    (root / "usr/share/polkit-1/rules.d/40-x.rules").write_text('// org.projectatomic.rpmostree1.rollback\n')
    p = subprocess.run([sys.executable, "-I", str(REPO / "image/build/polkit-check.py"), "--root", str(root)], capture_output=True, text=True)
    assert p.returncode == 1 and "40-x.rules" in p.stderr


def test_gap_the_build_check_refuses_a_link_for_tgos_rule(tmp_path):
    root = polkit_root(tmp_path)
    f = root / "usr/share/polkit-1/rules.d/49-tgos-rpm-ostree.rules"
    real = tmp_path / "real.rules"
    shutil.move(f, real); f.symlink_to(real)
    spec = importlib.util.spec_from_loader("pc", importlib.machinery.SourceFileLoader("pc", str(REPO / "image/build/polkit-check.py")))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    assert m.check(root), "a link at TGOS's rule passes the build check"


def test_gap_a_key_that_cannot_be_put_back_fails_the_unit_and_is_not_called_signed(tmp_path):
    good = {"default": [{"type": "reject"}], "transports": {"docker": {"": ANY}}}
    layout(tmp_path, good)
    p0 = run(tmp_path)                                       # the policy gets TGOS's rule first
    key = tmp_path / "etc" / Path(SRC["keys"][0]).relative_to("/etc")
    key.unlink(); key.mkdir(); (key / "x").write_text("x")   # a key path that cannot be replaced by a file
    p = run(tmp_path)
    assert p.returncode == 1 and "only with TGOS's signature" not in p.stdout, (p0.returncode, p.returncode, p.stdout)
