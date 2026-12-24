"""The log of a start holds no line that TGOS itself causes (D-384), and an installation that seals its files in a moment is told so (D-383)."""
import importlib.util
import os
import re
import subprocess
from pathlib import Path

import pytest

from tgos.status import collectors

REPO = Path(__file__).resolve().parents[1]
FILES, PIN = REPO / "image/files", REPO / "image/files/usr/lib/dracut/modules.d/99tgos-pin"


def load(path):
    spec = importlib.util.spec_from_file_location(path.stem.replace("-", "_"), path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


quiet, startlog, udev_check = load(REPO / "image/build/quiet-start.py"), load(REPO / "lab/startlog.py"), load(REPO / "image/build/udev-check.py")

# The lines around each edit, as Bazzite 45.20261221 has them
BASE = {
    "usr/lib/tmpfiles.d/home.conf": "# See tmpfiles.d(5) for details.\n\nQ /home 0755 - - -\nq /srv 0755 - - -\n",
    "usr/lib/tmpfiles.d/provision.conf": "f^ /etc/hosts - - - - network.hosts\n\n# Provision SSH key for root\nd- /root :0700 root :root -\nd- /root/.ssh :0700 root :root -\n",
    "usr/lib/tmpfiles.d/root.conf": "# See tmpfiles.d(5) for details.\n\nz / 555 - - -\n",
    "usr/lib/sysusers.d/openrazer.conf": "# group so unprivileged users can be granted access to them.\ng plugdev -\n",
    "etc/cups/cupsd.conf": "<Policy default>\n  <Limit CUPS-Add-Modify-Printer CUPS-Delete-Printer CUPS-Get-Devices>\n  </Limit>\n</Policy>\n<Policy authenticated>\n"
                           "  <Limit CUPS-Add-Modify-Printer CUPS-Delete-Printer>\n  </Limit>\n</Policy>\n<Policy kerberos>\n  <Limit Set-Printer-Attributes CUPS-Add-Modify-Printer>\n  </Limit>\n</Policy>\n",
    "usr/lib/udev/rules.d/99-input-remapper.rules": '# helpful commands:\nACTION=="add", SUBSYSTEM=="input", KERNEL=="event*", ENV{ID_PATH}!="platform-sound", ATTRS{phys}!="input-remapper*", '
                                                    'RUN+="/bin/input-remapper-control --command autoload --device $env{DEVNAME}"',
}


@pytest.fixture
def base(tmp_path):
    for name, text in BASE.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text)
    return tmp_path


def test_only_the_lines_that_can_only_fail_go(base):
    assert quiet.edit(base) == []
    now = {name: (base / name).read_text() for name in BASE}
    assert now["usr/lib/tmpfiles.d/home.conf"] == now["usr/lib/tmpfiles.d/root.conf"] == "# See tmpfiles.d(5) for details.\n\n"
    assert now["usr/lib/tmpfiles.d/provision.conf"] == BASE["usr/lib/tmpfiles.d/provision.conf"].replace("d- /root :0700 root :root -\n", "")
    assert now["usr/lib/sysusers.d/openrazer.conf"].endswith("\ng plugdev 46\n")
    cups = now["etc/cups/cupsd.conf"]
    assert cups.count("Set-Printer-Attributes") == 3 and cups.replace("Set-Printer-Attributes ", "") == BASE["etc/cups/cupsd.conf"].replace("Set-Printer-Attributes ", "")
    rule = now["usr/lib/udev/rules.d/99-input-remapper.rules"].splitlines()[1]
    assert ("99-input-remapper.rules", rule) in udev_check.KNOWN                     # the whole rule, as udev-check.py reads it
    again = quiet.edit(base)                                                          # nothing is done twice, and a base without the lines stops no build
    assert len(again) == len(quiet.EDITS) and {name: (base / name).read_text() for name in BASE} == now
    assert len(quiet.edit(base / "nothing")) == len(quiet.EDITS)


def test_the_build_makes_the_edits_before_it_reads_the_rules_and_packs_the_initramfs():
    build = (REPO / "image/build/build.sh").read_text()
    assert build.index("build/quiet-start.py") < build.index('build/udev-check.py"') < build.index("build-initramfs.sh\"")


def test_the_initramfs_finds_the_groups_and_leaves_bbr_to_the_system(tmp_path):
    """The part of install() that changes the file, run on what dracut copied. (That the module's nsswitch.conf arrives: test_initramfs_contents.py.)"""
    assert re.findall(r"^\w+:.*$", (PIN / "tgos-nsswitch.conf").read_text(), re.M) == ["passwd: files altfiles", "group: files altfiles"]
    part = re.search(r'^    if \[ -f "\$initdir/usr/lib/sysctl\.d/75-networking\.conf" \]; then\n.*?^    fi\n', (PIN / "module-setup.sh").read_text(), re.M | re.S)[0]
    run = lambda: subprocess.run(["bash", "-euc", part], env={**os.environ, "initdir": str(tmp_path)}, check=True)
    run()                                                                             # a base without the file
    f = tmp_path / "usr/lib/sysctl.d/75-networking.conf"
    f.parent.mkdir(parents=True)
    f.write_text("net.ipv4.tcp_congestion_control=bbr\nnet.ipv4.tcp_mtu_probing=1\nnet.ipv6.conf.all.use_tempaddr=2\n")
    run()
    assert f.read_text() == "net.ipv4.tcp_mtu_probing=1\nnet.ipv6.conf.all.use_tempaddr=2\n"


def test_udisks_asks_no_sata_disk_for_its_health_in_protected_mode_only():
    rule, = [x for x in (FILES / "usr/lib/udev/rules.d/61-tgos-disk-health.rules").read_text().splitlines() if x and not x.startswith("#")]
    parts = rule.split(", ")
    asks = [p for p in parts if "==" in p]
    assert parts.index('IMPORT{cmdline}="tgos.mode"') < parts.index('ENV{tgos.mode}=="protected"') < parts.index('ENV{ID_ATA_SMART_ACCESS}="none"')
    assert 'ENV{ID_ATA}=="1"' in asks and parts[-1] == 'ENV{ID_ATA_FEATURE_SET_SMART_ENABLED}=""'      # udisks 2.12.0 looks at this one before it asks, 2.12.1 at both


@pytest.mark.parametrize("wrote, reads", [
    ('LANG="de_DE.UTF-8"\n', "LANG=de_DE.UTF-8\n"), ('LANG="en_US.UTF-8"\nLC_TIME="sr_RS.UTF-8@latin"\n', "LANG=en_US.UTF-8\nLC_TIME=sr_RS.UTF-8@latin\n"),
    ("LANG=en_US.UTF-8\n", "LANG=en_US.UTF-8\n"), ('LANG="a b"\n', 'LANG="a b"\n')])
def test_the_installer_writes_the_language_as_the_login_screen_reads_it(wrote, reads, tmp_path):
    line = re.search(r"^(sed .*) /etc/locale\.conf &&", (REPO / "image/installer/interactive.ks").read_text(), re.M)[1]
    (tmp_path / "locale.conf").write_text(wrote)
    subprocess.run(["bash", "-euc", f"{line} {tmp_path}/locale.conf"], check=True)
    assert (tmp_path / "locale.conf").read_text() == reads


# --- the seal that is on its way (D-383) ------------------------------------------------------------------------------------------------------
SUM = "a" * 64
DAY = 86400


@pytest.fixture
def deployed(tmp_path):
    """The running version, and its .ostree.cfs as `ostree=` leads to it."""
    cfs = tmp_path / f"sysroot/ostree/boot.1/default/{SUM}/0/.ostree.cfs"
    cfs.parent.mkdir(parents=True)
    cfs.write_text("")
    (tmp_path / "proc").mkdir()
    (tmp_path / "proc/cmdline").write_text(f"root=UUID=x ostree=/ostree/boot.1/default/{SUM}/0 quiet\n")
    return tmp_path, cfs


@pytest.mark.parametrize("marked, age, up, coming", [
    (False, 60, 30, True),                     # a new installation: the walk begins two minutes into a start
    (False, 2 * DAY, 30, True),                # ... whose first starts were short
    (False, 4 * DAY, 30, False),               # after days something is in the way
    (True, 60, 600, True),                     # sealed since this start: the next one uses it
    (True, 600, 60, False),                    # sealed before this start, which did not use it
    (False, -60, 30, False), (True, -60, 600, False),                                                 # the clock is wrong: nothing is promised
])
def test_a_seal_is_promised_only_when_it_comes(deployed, marked, age, up, coming):
    root, cfs = deployed
    cfs.chmod(0o1644 if marked else 0o644)
    assert collectors.seal_is_coming(str(root), now=cfs.stat().st_ctime + age, up=up) is coming


@pytest.mark.parametrize("cmdline", ["quiet", "ostree=/ostree/boot.1/../../etc/0", f"xostree=/ostree/boot.1/default/{SUM}/0", f"ostree=/ostree/boot.1/default/{'b' * 64}/0"])
def test_a_version_that_is_not_found_promises_nothing(deployed, cmdline):
    root, _ = deployed
    (root / "proc/cmdline").write_text(cmdline + "\n")
    assert collectors.seal_is_coming(str(root)) is False


# --- the lab's reading of a log ----------------------------------------------------------------------------------------------------------------
OLD = ["systemd-udevd | /usr/lib/udev/rules.d/50-udev-default.rules:43 Failed to resolve group 'tty', ignoring: Unknown group", "systemd-tmpfiles | Failed to parse ACL \"group:adm:r--\", ignoring: Invalid argument",
       "systemd-sysctl | Couldn't write 'bbr' to 'net/ipv4/tcp_congestion_control', ignoring: No such file or directory", 'systemd-tmpfiles | "/srv" already exists and is not a directory.',
       "systemd-tmpfiles | fchmod() of / failed: Read-only file system", "(udev-worker) | event3: Process '/bin/input-remapper-control --command autoload --device /dev/input/event3' failed with exit code 1.",
       "(dprobe-wrapper) | lm_sensors.service: Referenced but unset environment variable evaluates to an empty string: BUS_MODULES, HWMON_MODULES",
       "cupsd | No limit for Set-Printer-Attributes defined in policy default - using CUPS-Add-Modify-Printers's policy."]


def entry(line, priority="4", **more):
    who, _, message = line.partition(" | ")
    return dict(PRIORITY=priority, SYSLOG_IDENTIFIER=who, MESSAGE=message, **more)


def test_the_lab_names_what_came_back_and_what_nobody_has_read():
    assert len(startlog.judge([entry(x) for x in OLD])[0]) == len(OLD)                # all eight are in the log of 0.1.10's developer build (E-750)
    back, errors, owners, others = startlog.judge([
        entry("kernel | Lockdown: fwupd: raw MSR access is restricted; see man kernel_lockdown.7"), entry("chronyd | it is broken", "3"), entry("chronyd | it is slow"),
        entry("plasmashell | QML error", "3", _SYSTEMD_USER_UNIT="plasma-plasmashell.service"), entry("kwin_wayland | bad", "2", _SYSTEMD_UNIT="user@966.service"), dict(PRIORITY="4", _COMM="x", MESSAGE=[104, 105])])
    assert back == [] and errors == ["chronyd | it is broken"] and others == ["chronyd | it is slow", "plasmashell | QML error", "kwin_wayland | bad", "x | hi"]
    assert owners == {startlog.TGOS: 1, "not read yet": 3, "the desktop's own messages": 2}
