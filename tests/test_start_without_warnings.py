"""The log of a start holds no line that TGOS itself causes (D-384), and an installation that seals its files in a moment is told so (D-383)."""
import errno
import importlib.machinery
import importlib.util
import json
import os
import re
import subprocess
from pathlib import Path

import pytest

from tgos.status import collectors

REPO = Path(__file__).resolve().parents[1]
FILES, PIN = REPO / "image/files", REPO / "image/files/usr/lib/dracut/modules.d/99tgos-pin"


def load(path):
    loader = importlib.machinery.SourceFileLoader(path.stem.replace("-", "_"), str(path))
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(m)
    return m


quiet, startlog, udev_check = load(REPO / "image/build/quiet-start.py"), load(REPO / "lab/startlog.py"), load(REPO / "image/build/udev-check.py")
migrate = load(FILES / "usr/libexec/tgos/tgos-verity-migrate")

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
    "usr/share/ublue-os/announcements/fcitx5-flatpak.msg.json": '{\n  "title": "Changes to Fcitx5 on Bazzite",\n  "seeMoreUrl": "appstream://org.fcitx.Fcitx5",\n  "seeMoreLabel": "y",\n  "body": "x"\n}\n',
    "usr/lib/udev/razer_mount": "#!/usr/bin/sh\n\n# Exit on error\nset -e\n\nmesg() {\n    echo \"$@\"\n}\n\nDRIVER=$1\nDEVICE_ID=$2\n\nmesg \"Driver $DRIVER\"\nmesg \"Device_ID $DEVICE_ID\"\n",
    "usr/lib/udev/rules.d/72-logitech-g923-rebind.rules": 'LABEL="g923_rebind_apply"\n\nRUN+="/bin/sh -c \'modprobe hid-logitech-dd 2>/dev/null; p=/sys/bus/hid/devices/%k/driver; echo goes on with $$p\'"\n',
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


def test_the_notice_about_fcitx5_comes_only_to_a_person_who_has_used_it(base):
    """/usr/libexec/bazzite-announcement reads "if" with jq and runs it with eval; anything but 0 leaves the notice out."""
    name = "usr/share/ublue-os/announcements/fcitx5-flatpak.msg.json"
    before = json.loads((base / name).read_text())
    quiet.edit(base)
    now = json.loads((base / name).read_text())
    asks = lambda: subprocess.run(["bash", "-c", '(eval "$1") || exit 3', "x", now["if"]], env={**os.environ, "HOME": str(base)}).returncode
    assert {k: v for k, v in now.items() if k != "if"} == before and asks() == 3
    (base / ".config/fcitx5").mkdir(parents=True)
    assert asks() == 0


@pytest.mark.parametrize("name, code", [("usr/lib/udev/razer_mount", 1), ("usr/lib/udev/rules.d/72-logitech-g923-rebind.rules", 1), ("usr/lib/sysusers.d/openrazer.conf", 0), (None, 0)])
def test_the_build_stops_when_the_base_does_something_else_with_a_new_keyboard(base, name, code, monkeypatch, capsys):
    if name:
        (base / name).write_text((base / name).read_text().replace("DEVICE_ID=$2", 'DEVICE_ID="$2"').replace("modprobe", "/usr/sbin/modprobe").replace("plugdev -", "plugdev 46"))
    monkeypatch.setattr("sys.argv", ["quiet-start.py", "--root", str(base)])
    assert quiet.main() == code
    assert (f"NOTE: /{name} has " in capsys.readouterr().err) is (name is not None)


@pytest.mark.parametrize("switch, goes_on", [("0\n", True), ("1\n", False), (None, True)], ids=["the PC is unlocked", "it is locked", "no such switch"])
def test_a_program_of_the_base_leaves_a_new_keyboard_its_plain_driver_while_the_pc_is_locked(base, switch, goes_on):
    """KI-551. evidence/fixes/razer-while-locked has the whole programs, with the real kernel and openrazer's driver."""
    assert quiet.LOCKED == "/sys/module/hid/parameters/ignore_special_drivers"       # the kernel's name for it
    assert f'PLAIN = Path("{quiet.LOCKED}")' in (REPO / "image/files/usr/libexec/tgos/tgos-devices-while-locked").read_text()      # the switch that the program turns
    quiet.edit(base)
    if switch:
        (base / "switch").write_text(switch)
    here = lambda text: (text.replace(quiet.LOCKED, str(base / "switch")).replace("/sys/bus/hid", str(base / "hid")), quiet.LOCKED in text)
    script, changed = here((base / "usr/lib/udev/razer_mount").read_text())
    assert changed and script.startswith("#!/usr/bin/sh\n")
    done = subprocess.run(["sh", "-s", "razerkbd", "0003:1532:0203.0001"], input=script, capture_output=True, text=True)
    whole = "Driver razerkbd\nDevice_ID 0003:1532:0203.0001\n"
    assert (done.returncode, done.stdout) == (0, whole if goes_on else "")
    (base / "hid/drivers/hid-generic/0003:1532:0203.0001").mkdir(parents=True)        # as a new one has it: only openrazer's own driver counts
    if not goes_on:
        assert subprocess.run(["sh", "-s", "razerkbd", "0003:1532:0203.0001"], input=script, capture_output=True, text=True).stdout == ""
    (base / "hid/drivers/hid-generic/0003:1532:0203.0001").rmdir()
    (base / "hid/drivers/razerkbd/0003:1532:0203.0001").mkdir(parents=True)           # one that was here before has openrazer's driver also at a locked PC, and the program gives its files to the group
    assert subprocess.run(["sh", "-s", "razerkbd", "0003:1532:0203.0001"], input=script, capture_output=True, text=True).stdout == whole
    rule, changed = here((base / "usr/lib/udev/rules.d/72-logitech-g923-rebind.rules").read_text())
    command = re.search(r"""RUN\+="/bin/sh -c '([^']*)'"$""", rule, re.M)[1]                    # udev takes "$$" for "$", and "%" for a word of its own
    assert changed and command.replace("%k", "").count("%") == 0 and "$" not in command.replace("$$", "")
    done = subprocess.run(["sh", "-c", command.replace("$$", "$").replace("modprobe", "true")], capture_output=True, text=True)
    assert (done.returncode, done.stdout) == (0, f"goes on with {base}/hid/devices/%k/driver\n" if goes_on else "")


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
    rules = [x.split(", ") for x in (FILES / "usr/lib/udev/rules.d/61-tgos-disk-health.rules").read_text().splitlines() if x and not x.startswith("#")]
    for rule in rules:
        assert 'ENV{ID_ATA}=="1"' in rule and 'ENV{DEVTYPE}=="disk"' in rule
        # udev looks at a rule's ENV{} before it runs its IMPORT, so the word of the start's line has to come from an earlier rule. (The first form had both in one and never matched.)
        assert not ('IMPORT{cmdline}="tgos.mode"' in rule and any("ENV{tgos.mode}" in p for p in rule))
    first, last = rules
    assert first[-1] == 'IMPORT{cmdline}="tgos.mode"' and last[-3:] == ['ENV{tgos.mode}=="protected"', 'ENV{ID_ATA_SMART_ACCESS}="none"', 'ENV{ID_ATA_FEATURE_SET_SMART_ENABLED}=""']
    # udisks 2.12.0 looks at the last one before it asks, 2.12.1 at both


def test_the_key_remapper_is_asked_only_while_it_is_there():
    drop_in = (FILES / "usr/lib/systemd/system/input-remapper.service.d/20-tgos-says-it-is-there.conf").read_text()
    tested, = re.findall(r'TEST=="([^"]+)"', next(new for name, _, new, _, _ in quiet.EDITS if name.endswith("99-input-remapper.rules")))
    assert f"\nExecStartPost=/usr/bin/touch {tested}\n" in drop_in and f"\nExecStopPost=/usr/bin/rm -f {tested}\n" in drop_in


@pytest.mark.parametrize("wrote, reads", [
    ('LANG="de_DE.UTF-8"\n', "LANG=de_DE.UTF-8\n"), ('LANG="en_US.UTF-8"\nLC_TIME="sr_RS.UTF-8@latin"\n', "LANG=en_US.UTF-8\nLC_TIME=sr_RS.UTF-8@latin\n"),
    ("LANG=en_US.UTF-8\n", "LANG=en_US.UTF-8\n"), ('LANG="a b"\n', 'LANG="a b"\n')])
def test_the_installer_writes_the_language_as_the_login_screen_reads_it(wrote, reads, tmp_path):
    line = re.search(r"^(sed .*) /etc/locale\.conf &&", (REPO / "image/installer/interactive.ks").read_text(), re.M)[1]
    (tmp_path / "locale.conf").write_text(wrote)
    subprocess.run(["bash", "-euc", f"{line} {tmp_path}/locale.conf"], check=True)
    assert (tmp_path / "locale.conf").read_text() == reads


# --- the seal that is on its way (D-383) ------------------------------------------------------------------------------------------------------
SUM, NAME = "a" * 64, "b" * 64 + ".0"
DAY = 86400


@pytest.fixture
def deployed(tmp_path):
    """The running version as `ostree=` leads to it, and its .ostree.cfs."""
    cfs, link = tmp_path / f"sysroot/ostree/deploy/default/deploy/{NAME}/.ostree.cfs", tmp_path / f"sysroot/ostree/boot.1/default/{SUM}/0"
    for folder in (cfs.parent, link.parent, tmp_path / "proc", tmp_path / "run"):
        folder.mkdir(parents=True)
    cfs.write_text("")
    link.symlink_to(f"../../../deploy/default/deploy/{NAME}")
    (tmp_path / "proc/cmdline").write_text(f"root=UUID=x ostree=/ostree/boot.1/default/{SUM}/0 quiet\n")
    return tmp_path, cfs


@pytest.mark.parametrize("marked, told, age, possible, coming", [
    (False, None, 60, True, True),                                 # a new installation: the walk begins two minutes into a start
    (False, None, 2 * DAY, True, True),                            # ... whose first starts were short
    (False, f"sealed {'c' * 64}.0\nleft {'c' * 64}.1\n", 60, True, True),                  # it speaks of other versions only
    (False, None, 4 * DAY, True, False),                           # after days something is in the way
    (False, None, 60, False, False),                               # a file system without fs-verity
    (False, f"left {NAME}\n", 600, True, False),                   # the walk ended in this start and left the version without: it failed, or greenboot's check did
    (False, None, -60, True, False),                               # the clock is wrong: nothing is promised
    (True, f"sealed {NAME}\n", 600, True, True),                   # sealed in this start: the next one uses it
    (True, f"left {NAME}\nsealed {NAME}\n", 600, True, True),      # ... by the second run
    (True, None, 600, True, False), (True, f"sealed {'c' * 64}.0\n", 600, True, False),       # sealed before this start, which did not use it
])
def test_a_seal_is_promised_only_when_it_comes(deployed, marked, told, age, possible, coming):
    root, cfs = deployed
    cfs.chmod(0o1644 if marked else 0o644)
    if told:
        (root / "run/tgos-verity").write_text(told)
    assert collectors.seal_is_coming(str(root), now=cfs.stat().st_ctime + age, possible=lambda path: possible and path == cfs) is coming


@pytest.mark.parametrize("cmdline", ["quiet", "ostree=/ostree/boot.1/../../etc/0", f"xostree=/ostree/boot.1/default/{SUM}/0", f"ostree=/ostree/boot.1/default/{'d' * 64}/0"])
def test_a_version_that_is_not_found_promises_nothing(deployed, cmdline):
    root, _ = deployed
    (root / "proc/cmdline").write_text(cmdline + "\n")
    assert collectors.seal_is_coming(str(root), possible=lambda path: True) is False


@pytest.mark.parametrize("answer, possible", [(None, True), (errno.ENODATA, True), (errno.EOPNOTSUPP, False), (errno.ENOTTY, False)])
def test_the_kernel_says_whether_a_file_can_be_sealed(tmp_path, monkeypatch, answer, possible):
    def ioctl(f, request, room, change):
        assert request == migrate.FS_IOC_MEASURE_VERITY and len(room) == 68 and room[2] == 64
        if answer:
            raise OSError(answer, "")
        return 0
    monkeypatch.setattr(collectors.fcntl, "ioctl", ioctl)
    (tmp_path / "x").write_text("")
    assert collectors._can_be_sealed(tmp_path / "x") is possible and collectors._can_be_sealed(tmp_path / "gone") is False


def test_the_program_that_seals_says_what_it_did_in_this_start(deployed, monkeypatch):
    """The program itself writes what seal_is_coming() reads: for each deployment, whatever ended the run."""
    root, cfs = deployed
    (root / "sysroot/ostree/repo/objects").mkdir(parents=True)
    (root / "run/ostree-booted").write_text("")
    monkeypatch.setattr(migrate, "syncfs", lambda fd: 0)
    now, state, told = cfs.stat().st_ctime + 1, ["missing"], root / "run/tgos-verity"

    def answer(argv, value="no", greenboot="active"):
        return subprocess.CompletedProcess(argv, 0, (greenboot if argv[0] == "systemctl" else value) + "\n", "")

    def run(runner=answer, sysroot=lambda r: None, **k):
        return migrate.main(root, runner, lambda path: state[0], sysroot, lambda fd, name: state.__setitem__(0, "enabled") or "enabled", **k)
    coming = lambda: collectors.seal_is_coming(str(root), now=now, possible=lambda path: True)
    assert run(only_setting=True) == 0 and not told.exists() and coming()             # at the beginning of the start
    for other in (dict(sysroot=lambda r: "no room"), dict(runner=lambda argv: answer(argv, greenboot="failed"))):
        run(**other)
        assert told.read_text() == f"left {NAME}\n" and not coming()
        told.unlink()
    monkeypatch.setattr(migrate, "_asked", [15])                                      # the PC shuts down
    assert run() == 0 and not told.exists()
    monkeypatch.setattr(migrate, "_asked", [])
    state[0] = "missing"
    assert run() == 0 and told.read_text() == f"sealed {NAME}\n" and coming()
    update = cfs.parents[1] / f"{'c' * 64}.0/.ostree.cfs"                                # an update is loaded in the same start, and the program runs again
    update.parent.mkdir()
    update.write_text("")
    assert run() == 0 and told.read_text().splitlines() == [f"sealed {NAME}", f"sealed {update.parent.name}"] and coming()
    told.unlink()                                                                     # the next start
    assert run() == 0 and not told.exists() and not coming()


def test_the_answer_reaches_the_policy(monkeypatch):
    log = REPO / "tests/vectors/fc45-generic/eventlog.bin"
    for coming in (True, False):
        monkeypatch.setattr(collectors, "seal_is_coming", lambda: coming)
        assert collectors.collect_local_measured_boot(str(log)).context.seal_coming is coming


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
    early = startlog.judge([entry(f"sshd-session | fatal: {x}", "2") for x in ("Access denied for user tgos by PAM account configuration [preauth]", "something else")])
    assert early[1] == ["sshd-session | fatal: something else"] and early[2] == {startlog.VM: 1, "not read yet": 1}
