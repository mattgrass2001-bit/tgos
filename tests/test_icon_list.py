"""TGOS's icon is in the list of icons that Plasma reads (E-522): the two lines of image/build/build.sh, run on a folder of this test with a stand-in for GTK's program."""
import re
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
BUILD = (REPO / "image/build/build.sh").read_text(encoding="utf-8")


def lines() -> str:
    found = re.search(r"^gtk-update-icon-cache .*\n^grep .*icon-theme\.cache.*$", BUILD, re.M)
    assert found, "build.sh makes no new list of the icons"
    return found[0]


@pytest.mark.parametrize("installed", [True, False])
def test_the_build_stops_when_the_icon_is_not_in_the_list(tmp_path, installed):
    folder = tmp_path / "hicolor"
    (folder / "scalable/apps").mkdir(parents=True)
    (folder / "scalable/apps/steam.svg").write_text("")
    (folder / "icon-theme.cache").write_bytes(b"\0steam\0")          # the base's own list, which does not know TGOS
    if installed:
        (folder / "scalable/apps/org.tgos.Dashboard.svg").write_text("")
    tool = tmp_path / "bin/gtk-update-icon-cache"
    tool.parent.mkdir()
    tool.write_text('#!/bin/bash\nfor f; do :; done\nfind "$f" -name "*.svg" -printf "%f\\0" >"$f/icon-theme.cache"\n')
    tool.chmod(0o755)
    r = subprocess.run(["bash", "-euo", "pipefail", "-c", f"PATH={tool.parent}:$PATH\n" + lines().replace("/usr/share/icons/hicolor", str(folder))], capture_output=True, text=True)
    assert r.returncode == (0 if installed else 1), r.stderr


def test_the_list_is_made_after_everything_is_installed():
    assert BUILD.index("bash \"$inst\" /") < BUILD.index(lines())
    assert "/usr/share/icons" not in BUILD[BUILD.index(lines()) + len(lines()):]


def test_the_icon_that_the_list_must_hold_is_the_one_that_the_desktop_files_name():
    names = {m for f in (REPO / "packaging/dashboard").glob("*.desktop") for m in re.findall(r"^Icon=(.+)$", f.read_text(encoding="utf-8"), re.M)}
    assert names == {"org.tgos.Dashboard"} and (REPO / "packaging/dashboard/org.tgos.Dashboard.svg").is_file()
