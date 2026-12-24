"""A developer build has the number of the version it leads up to and is called its pre-release (D-425). UNIT: the real branding.py on an os-release like Bazzite's; the lab's test of the way
from a tested version to a developer build and back runs in a VM (E-845)."""
from __future__ import annotations

import importlib.machinery
import importlib.util
import re
import subprocess
import sys
from pathlib import Path

import pytest

from tgos import bootentries

REPO = Path(__file__).resolve().parents[1]
BAZZITE = '''NAME="Bazzite"
VERSION="45.20261221 (Kinoite)"
RELEASE_TYPE=stable
ID=bazzite
ID_LIKE="fedora"
VERSION_ID=45
VERSION_CODENAME="Holographic"
PRETTY_NAME="Bazzite"
VARIANT="Kinoite"
VARIANT_ID=bazzite
OSTREE_VERSION='45.20261221'
BUILD_ID="Stable (F45.20261221)"
'''


def system(tmp_path: Path, build: str) -> dict[str, str]:
    """os-release of an image built with the build id BUILD."""
    f = tmp_path / "os-release"
    f.write_text(BAZZITE)
    subprocess.run([sys.executable, "-I", str(REPO / "image/build/branding.py"), "--os-release", str(f), "--tgos-version", "0.9.0", "--image-version", "45.20261221-tgos.0.9.0", "--base-image",
                    "ghcr.io/ublue-os/bazzite@sha256:" + "0" * 64, "--build-id", build, "--info-out", str(tmp_path / "info.json")], check=True, capture_output=True)
    return dict(re.findall(r'^(\w+)="?([^"\n]*)"?$', f.read_text(), re.M))


def program():
    path = REPO / "image/files/usr/libexec/tgos/tgos-failed-updates"
    loader = importlib.machinery.SourceFileLoader("tgos_failed_updates_pre", str(path))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    return module


@pytest.mark.parametrize("build, name", [("dev-g59f3635", "TGOS 0.9.0 pre-release (Bazzite-based)"), ("dev-20261224", "TGOS 0.9.0 pre-release (Bazzite-based)"), ("release", "TGOS (Bazzite-based)")])
def test_the_system_says_that_it_is_a_pre_release(tmp_path, build, name):
    """The tested version keeps the name that the guide, the help page and the dashboard give for its line in the boot menu."""
    found = system(tmp_path, build)
    assert found["PRETTY_NAME"] == name
    assert found["TGOS_VERSION"] == "0.9.0" and found["OSTREE_VERSION"] == "45.20261221-tgos.0.9.0"          # the number itself stays as the programs read it
    assert found["BUILD_ID"].startswith(f"TGOS 0.9.0 {build} on Bazzite ")


def test_the_boot_menu_can_be_read_with_that_name(tmp_path):
    """ostree writes the title from PRETTY_NAME; TGOS finds the line's place in the menu by its end."""
    title = system(tmp_path, "dev-g59f3635")["PRETTY_NAME"] + " (ostree:1)"
    read = bootentries.parse_bls(f"title {title}\nversion 1\noptions root=UUID=x rw ostree=/ostree/boot.1/default/{'a' * 64}/0 tgos.mode=protected\nlinux /ostree/x/vmlinuz\n")
    assert (read.title, read.ostree_index) == (title, 1)


def test_the_page_updates_calls_only_a_developer_build_a_pre_release():
    fu, digest = program(), "sha256:" + "ab" * 32
    d = {"version": "45.20261221-tgos.0.9.0", "container-image-reference-digest": digest}
    at = "ostree-image-signed:docker://ghcr.io/mattgrass2001-bit/"
    assert fu.words(d | {"container-image-reference": at + "tgos-dev:latest"}) == "TGOS 0.9.0 pre-release (build abababababab)"
    assert fu.words(d | {"container-image-reference": at + "tgos-nvidia-dev@" + digest}) == "TGOS 0.9.0 pre-release (build abababababab)"
    dev, old = d | {"container-image-reference": at + "tgos-dev:latest"}, d | {"version": "45.20261221-tgos.0.1.10", "container-image-reference-digest": "sha256:" + "cd" * 32}
    assert (fu.label(dev, old), fu.label(old, dev), fu.label(d, None)) == ("0.9.0 pre-release", "0.1.10", "0.9.0")          # the notice after the change
    assert fu.words(d | {"container-image-reference": at + "tgos:stable"}) == "TGOS 0.9.0"


def test_the_lab_asks_githubs_registry_and_judges_the_way_back():
    run, test = (REPO / "lab/github/run.sh").read_text(), (REPO / "lab/github-dev-test.sh").read_text()
    assert 'developer-*) pc "${2#developer-}" ;;' in run
    assert 'if [[ $1 == developer-* ]]; then real_registry && "$REPO/lab/github-dev-test.sh" tgos-dev "${1#developer-}" "${@:2}"; return; fi' in run     # never the lab's own registry
    back = test[test.index('step "back: $OLD chosen'):]
    assert test.index("sudo ostree admin pin 0") < test.index("sudo ujust tgos-updates dev 2>&1") and "python3 -I /var/tmp/load-dev-build.py --digest $DIGEST 2>&1; echo rc" in test and "timeout -s TERM 20 python3" in test and back.count('healthy "$s"') == 4 and "$OLD runs again, starts next" in back
    assert test.rstrip().endswith('| tee -a "$OUT"') and 'RESULT: FAIL" | tee -a "$OUT"; exit 1' in test
