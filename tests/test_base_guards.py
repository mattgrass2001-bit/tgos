"""KI-493: what a later Bazzite base could change without a word, and TGOS's updates and its way back rely on. build.sh's own lines run in an image tree under
tmp_path that has the parts of today's base (read in the base of 0.1.10 and of the developer builds, 45.20261207)."""
import re
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
BUILD = (REPO / "image/build/build.sh").read_text()
CONF = 'GREENBOOT_MAX_BOOT_ATTEMPTS=3\nDISABLED_HEALTHCHECKS=("01_repository_dns_check.sh" "01_update_platforms_check.sh")\n'


def lines():
    m = re.search(r"\n(on=\$\(find /etc/systemd/system.*?read D-217 again\"[^\n]*\n)", BUILD, re.S)
    assert m[1].count("exit 1; }") == 6
    return m[1]


def tree(root):
    for name, text in {"usr/lib/systemd/system/rpm-ostreed-automatic.timer": "", "usr/lib/systemd/system/bootc-fetch-apply-updates.timer": "",
                       "etc/systemd/system/timers.target.wants/uupd.timer": "", "usr/lib/greenboot/check/required.d/01_repository_dns_check.sh": "",
                       "usr/lib/greenboot/check/required.d/02_watchdog.sh": "", "usr/lib/greenboot/check/wanted.d/01_update_platforms_check.sh": "",
                       "etc/greenboot/greenboot.conf": CONF, "usr/lib64/libostree-1.so.1": "\0ostree-finalize-staged.service failed on previous boot: %s\0",
                       "usr/libexec/bootupd": "\0Updates available: \0output `Updates available: ` to standard output\0", "usr/lib/efi/grub2/x": "", "usr/lib/efi/shim/x": ""}.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
    (root / "etc/greenboot/check/required.d").mkdir(parents=True)


def run(root, script):
    for top in ("/etc/systemd", "/etc/greenboot", "/usr/lib/systemd", "/usr/lib/greenboot", "/usr/lib64", "/usr/libexec", "/usr/lib/efi"):
        script = re.sub(rf"(?<![\w.]){re.escape(top)}", f"{root}{top}", script)
    return subprocess.run(["bash", "-euo", "pipefail", "-c", script], capture_output=True, text=True)


def test_todays_base_passes(tmp_path):
    tree(tmp_path)
    r = run(tmp_path, lines())
    assert r.returncode == 0, r.stderr


@pytest.mark.parametrize("name, text, says", [
    ("etc/systemd/system/timers.target.wants/rpm-ostreed-automatic.timer", "", "switches on another updater"),
    ("usr/lib/systemd/system/timers.target.wants/bootc-fetch-apply-updates.timer", "", "switches on another updater"),
    ("usr/lib/greenboot/check/required.d/03_network.sh", "", "greenboot runs other checks"),
    ("etc/greenboot/check/required.d/base.sh", "", "greenboot runs other checks"),
    ("etc/greenboot/greenboot.conf", CONF.replace('"01_repository_dns_check.sh" ', ""), "switches off other checks"),
    ("etc/greenboot/greenboot.conf", CONF.replace("DISABLED", "#DISABLED"), "switches off other checks"),
    ("usr/lib64/libostree-1.so.1", "\0ostree-finalize-staged.service: the last start failed: %s\0", "ostree words a failed update in another way"),
    ("usr/libexec/bootupd", "\0Update available for \0output `Updates available: ` to standard output\0", "bootupd words its news in another way"),
    ("usr/lib/efi/fwupd-efi/x", "", "has other parts than GRUB and shim")])
def test_the_build_stops_at_what_a_person_has_to_read(tmp_path, name, text, says):
    tree(tmp_path)
    (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / name).write_text(text)
    r = run(tmp_path, lines())
    assert r.returncode == 1 and says in r.stderr, r.stderr


def test_a_check_that_is_a_link_counts_too(tmp_path):
    """greenboot follows it (`is_file()` in its run_scripts)."""
    tree(tmp_path)
    (tmp_path / "usr/lib/greenboot/check/required.d/03_network.sh").symlink_to("/usr/libexec/network-check")
    r = run(tmp_path, lines())
    assert r.returncode == 1 and "greenboot runs other checks" in r.stderr


def test_a_base_without_the_check_of_the_watchdog_is_read_too(tmp_path):
    tree(tmp_path)
    (tmp_path / "usr/lib/greenboot/check/required.d/02_watchdog.sh").unlink()
    assert run(tmp_path, lines()).returncode == 1


@pytest.mark.parametrize("missing", ["", "bootc", "rpm-ostree"])
@pytest.mark.parametrize("how", ["not there", "says nothing"])
def test_a_base_without_bootc_or_rpm_ostree_stops_the_build(tmp_path, missing, how):
    """The two wrappers hand on to the base's program; the versions of two missing programs were equal, and the build went on."""
    m = re.search(r"\n(for t in bootc rpm-ostree; do\n.*?\ndone\n)", BUILD, re.S)
    ours, base, conf = tmp_path / "usr/libexec/tgos", tmp_path / "usr/bin", tmp_path / "usr/lib/systemd/system/uupd.service.d/20-tgos-failed-updates.conf"
    for d in (ours, base, conf.parent):
        d.mkdir(parents=True)
    conf.write_text("".join(f"Environment=UUPD_{n}_BINARY={ours}/tgos-ask-first-{t}\n" for n, t in (("BOOTC", "bootc"), ("RPMOSTREE", "rpm-ostree"))))
    for t in ("bootc", "rpm-ostree"):
        if t != missing or how == "says nothing":
            (base / t).write_text("#!/bin/sh\n" + (f"echo {t} 1.2\n" if t != missing else ""))
            (base / t).chmod(0o755)
        (ours / f"tgos-ask-first-{t}").write_text(f"#!/bin/sh\n[ -x {base}/{t} ] && exec {base}/{t} \"$@\"\nexit 0\n")
        (ours / f"tgos-ask-first-{t}").chmod(0o755)
    r = subprocess.run(["bash", "-euo", "pipefail", "-c", m[1].replace("/usr/", f"{tmp_path}/usr/")], capture_output=True, text=True)
    assert (r.returncode == 0) == (not missing), r.stderr
    assert not missing or f"the base has no {missing}" in r.stderr
