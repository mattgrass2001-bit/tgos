"""tests/lab_files.py decides whether a test may read a file that only the lab has. On the development PC outside the lab,
/srv/tgos-lab exists and parts of it belong to root, and the old checks (`Path.exists()`) raised PermissionError there, which stopped
three test files (evidence/fixes/test-reliability/README.md). Root can read anything, so here the refusals are made by stand-ins."""
import errno
import os
from pathlib import Path

import lab_files


def test_a_readable_file_and_folder_count(tmp_path):
    (tmp_path / "f").write_text("x")
    assert lab_files.readable(tmp_path / "f") and lab_files.readable(tmp_path)


def test_a_missing_path_does_not(tmp_path):
    assert not lab_files.readable(tmp_path / "nothing") and not lab_files.readable(tmp_path / "nothing" / "deeper")


def test_a_path_in_a_folder_this_user_may_not_enter_does_not_and_never_raises(tmp_path, monkeypatch):
    shut = tmp_path / "keys-src"
    (shut / "shim").mkdir(parents=True)
    stat = os.stat

    def refuse(path, *a, **kw):                             # what the kernel answers a normal user inside a folder of mode 700
        if str(path).startswith(f"{shut}/"):
            raise PermissionError(errno.EACCES, "Permission denied", str(path))
        return stat(path, *a, **kw)
    monkeypatch.setattr(os, "stat", refuse)
    assert not lab_files.readable(shut / "shim") and not lab_files.readable(shut / "shim" / "shimx64.efi")


def test_a_file_or_folder_this_user_may_not_read_does_not(tmp_path, monkeypatch):
    (tmp_path / "f").write_text("x")
    monkeypatch.setattr(os, "access", lambda path, mode, **kw: False)
    assert not lab_files.readable(tmp_path / "f") and not lab_files.readable(tmp_path)


def test_the_lab_only_tests_ask_it():
    here = Path(__file__).parent
    for name, asks in (("test_boot_path.py", "lab_files.readable(ALMA_SHIM_IN_LAB)"),
                       ("test_bootpath_anchor.py", 'lab_files.readable(LAB_GRUB / "cc-x")'),
                       ("test_bootpath_anchor.py", "lab_files.readable(LAB_GRUB)"),
                       ("test_round4c.py", "lab_files.readable(kernel)")):
        text = (here / name).read_text()
        assert asks in text, (name, asks)
    for name in ("test_boot_path.py", "test_bootpath_anchor.py", "test_round4c.py"):
        text = (here / name).read_text()
        for bad in ("ALMA_SHIM_IN_LAB.exists()", "LAB_GRUB.exists()", '(LAB_GRUB / "cc-x").exists()', "kernel.exists()"):
            assert bad not in text, (name, bad)
