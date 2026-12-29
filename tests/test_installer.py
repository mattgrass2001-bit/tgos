"""What the installer does beyond Anaconda: the PC's clock chip, the key of the TGOS kernel as a file, the password that a user needs, and the page that says what the blue screen will ask.
The kickstart sections run here themselves, taken from the text that lab/image-iso.sh gives to bootc-image-builder, with stand-ins for the programs that would touch the PC. The pages run
with stand-ins for Anaconda and GTK; what they look like is in evidence/fixes/real-pc/installer."""
from __future__ import annotations

import configparser
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import time
import tomllib
import types
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

import pytest

REPO = Path(__file__).resolve().parents[1]
KS = REPO / "image/installer"
PRODUCT = KS / "product"
ADDON = PRODUCT / "usr/share/anaconda/addons/org_tgos_kernel_key"
PASSWORD_PAGE = PRODUCT / "usr/share/anaconda/addons/org_tgos_user_password/tui/spokes/user_password.py"
CHICAGO = Path("/usr/share/zoneinfo/America/Chicago")


def kickstart(tmp: Path, kind: str, stock: bool = False) -> str:
    """The kickstart text of one of the two installers, made by the script's own functions (STOCK: lab/image-iso.sh --stock)."""
    src = (REPO / "lab/image-iso.sh").read_text(encoding="utf-8")
    part = src[src.index("write_cfg() {"):src.index("make_qcow2_cfg() {")]
    setup = ('set -eu\ndie() { echo "$1" >&2; exit 1; }\nensure_lab_key() { :; }\nKS="$1"; O="$2"; OUT=$O; LAB_KEYS=$O; EVID=$O/ev; mkdir -p "$EVID"; echo key >"$O/lab_ed25519.pub"\n'
             'openssl() { echo hash; }\nINTERACTIVE_CFG=$O/interactive.toml; UNATTENDED_CFG=$O/unattended.toml\n' + ("STOCK=1\n" if stock else ""))
    r = subprocess.run(["bash", "-c", setup + part + f"\nmake_{kind}_cfg\n", "bash", str(KS), str(tmp)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return tomllib.loads((tmp / f"{kind}.toml").read_text(encoding="utf-8"))["customizations"]["installer"]["kickstart"]["contents"]


def sections(text: str, head: str) -> list[tuple[str, str]]:
    """(options, script) of every %pre, %post ... section, in order."""
    return [(m[1].strip(), m[2]) for m in re.finditer(rf"(?ms)^%{head}\b(?!-)([^\n]*)\n(.*?)^%end$", text)]


# --- the clock chip ---------------------------------------------------------------------------------------------------------------------------------------------------------

# Programs that the installer's system has (install.img of the 0.1.7 medium, Fedora 45). Many of Fedora's everyday programs are missing there, `timeout` and `cmp` for example.
REAL_PROGRAMS = ("cat", "cut", "grep", "readlink", "sed")
UPTIME = 400                                                                                                             # the PC has been on for so many seconds
STAND_INS = {
    # The chip is two files, as the kernel shows it. hwclock without a time zone in its environment takes UTC for local time, like in the installer. And as long as the kernel is in its sync
    # mode ("synced"), it writes UTC over whatever hwclock has written.
    # It refuses what util-linux 2.39's hwclock refuses (sys-utils/hwclock.c; its messages): an unknown option, two functions, --utc with --localtime, and --noadjfile without --utc or
    # --localtime or with --adjfile or --update-drift. A long option may be cut short while it stays unique (getopt_long), as Anaconda's --local. Only --systohc is played (installer tester F1).
    "hwclock": '''#!/usr/bin/bash
echo "hwclock TZ=${TZ:-} $*" >>"$T/log"
refuse() { echo "hwclock: $*" >&2; exit 1; }
LONG=" adjust show hctosys systohc systz set get predict localtime utc noadjfile adjfile update-drift test verbose rtc date delay "
fns=() zone=() noadj="" adjfile="" drift=""
for arg in "$@"; do
  case "$arg" in
    -a) name=adjust;; -r) name=show;; -s) name=hctosys;; -w) name=systohc;; -l) name=localtime;; -u) name=utc;; -v) name=verbose;;
    --?*) name=${arg#--}; name=${name%%=*}
          if [[ "$LONG" != *" $name "* ]]; then
            hits=(); for o in $LONG; do [[ "$o" != "$name"* ]] || hits+=("$o"); done
            (( ${#hits[@]} != 0 )) || refuse "unrecognized option '$arg'"
            (( ${#hits[@]} == 1 )) || refuse "option '$arg' is ambiguous"
            name=${hits[0]}
          fi;;
    -?*) refuse "invalid option -- '${arg#-}'";;
    *) refuse "too many arguments given";;
  esac
  case "$name" in
    adjust|show|hctosys|systohc|systz|set|get|predict) fns+=("--$name");; localtime|utc) zone+=("--$name");;
    noadjfile) noadj=1;; adjfile) adjfile=1;; update-drift) drift=1;;
  esac
done
(( ${#fns[@]} <= 1 )) || refuse "mutually exclusive arguments: ${fns[*]}"
(( ${#zone[@]} <= 1 )) || refuse "mutually exclusive arguments: --localtime --utc"
[[ -z "$noadj" || -z "$adjfile" ]] || refuse "mutually exclusive arguments: --adjfile --noadjfile"
[[ -z "$noadj" || -z "$drift" ]] || refuse "mutually exclusive arguments: --noadjfile --update-drift"
[[ -z "$noadj" || ${#zone[@]} == 1 ]] || refuse "With --noadjfile, you must specify either --utc or --localtime"
[[ "${fns[*]}" == --systohc ]] || { echo "the stand-in for hwclock plays --systohc only, not: $*" >&2; exit 99; }
[[ ! -e "$T/broken-chip" ]] || { echo "hwclock: ioctl(RTC_SET_TIME) failed" >&2; exit 1; }
[[ "${zone[*]}" == --utc ]] && TZ=UTC0
write() { date "$@" +%F >"$T/rtc0/date"; date "$@" +%T >"$T/rtc0/time"; }
export TZ=${TZ:-UTC0}; write
[[ ! -e "$T/synced" ]] || write -u
''',
    # The installer's clock is the test's own clock plus the seconds in "clock".
    "date": '''#!/usr/bin/bash
now=$(( $(/usr/bin/date +%s) + $(/usr/bin/cat "$T/clock") ))
if [[ "$1" == -s ]]; then
  echo "date $*" >>"$T/log"; /usr/bin/rm -f "$T/synced"; to=${2#@}; echo $(( ${to%.*} - now + $(/usr/bin/cat "$T/clock") )) >"$T/clock"
elif [[ " $* " == *" -d "* || " $* " == *" -r "* ]]; then exec /usr/bin/date "$@"
else exec /usr/bin/date -d "@$now" "$@"; fi
''',
    "chronyc": '''#!/usr/bin/bash
[[ -e "$T/chronyd" ]] || { echo "506 Cannot talk to daemon"; exit 1; }
printf 'Reference ID    : C0A80001 (192.168.0.1)\\nStratum         : 3\\nLeap status     : %s\\n' "$(/usr/bin/cat "$T/chronyd")"
''',
    "systemctl": '''#!/usr/bin/bash
echo "systemctl $*" >>"$T/log"; [[ "$*" != "stop chronyd" ]] || /usr/bin/rm -f "$T/chronyd"
'''}


class Pc:
    """The installer's world: the new system under sysroot, the chip, the kernel's and chronyd's state."""

    def __init__(self, tmp: Path, text: str, windows: bool):
        self.t, self.text = tmp, text
        for d in ("bin", "rtc0", "sysroot/etc", "sysroot/root", "etc"):
            (tmp / d).mkdir(parents=True)
        for name, code in STAND_INS.items():
            (tmp / "bin" / name).write_text(code)
            (tmp / "bin" / name).chmod(0o755)
        for name in REAL_PROGRAMS:
            (tmp / "bin" / name).symlink_to(shutil.which(name))
        (tmp / "sysroot/usr").symlink_to("/usr")
        (tmp / "sysroot/etc/localtime").symlink_to("../usr/share/zoneinfo/America/Chicago")
        (tmp / "sysroot/etc/adjtime").write_text("0.0 0 0.0\n0\n" + ("LOCAL\n" if windows else "UTC\n"))
        (tmp / "clock").write_text("0\n")
        (tmp / "uptime").write_text(f"{UPTIME}.25 1600.00\n")
        (tmp / "buildstamp").write_text("[Main]\nproduct = TGOS\n")
        os.utime(tmp / "buildstamp", (1, time.time() - 30 * 86400))                                                      # the medium is a month old
        (tmp / "etc/chrony.conf").write_text("pool 2.fedora.pool.ntp.org iburst\ndriftfile /var/lib/chrony/drift\nmakestep 1.0 3\nrtcsync\nntsdumpdir /var/lib/chrony\n")

    def set_clock(self, seconds: int):
        """The installer's clock is this much ahead of the real time."""
        (self.t / "clock").write_text(f"{seconds}\n")

    def run(self, script: str) -> subprocess.CompletedProcess:
        for old, new in (("/mnt/sysroot", "/sysroot"), ("/sys/class/rtc", ""), ("/run/tgos-clock-at-start", "/clock-at-start"), ("/run/tgos-clock-onerror-ran", "/onerror-ran"), ("/etc/chrony.conf", "/etc/chrony.conf"),
                         ("/.buildstamp", "/buildstamp"), ("/proc/uptime", "/uptime")):
            script = script.replace(old, f"{self.t}{new}")
        # "bash --posix": what /bin/sh is in the installer (Fedora), also if the tests run on a system with another sh.
        r = subprocess.run([shutil.which("bash"), "--posix", "-c", script], capture_output=True, text=True, env={"PATH": f"{self.t}/bin", "T": str(self.t)})
        assert "command not found" not in r.stderr, r.stderr
        return r

    def start(self):
        for _, script in sections(self.text, "pre"):
            assert self.run(script).returncode == 0

    def finish(self) -> str:
        """Anaconda's own last step for the clock (hwclock --systohc --local or --utc, without a time zone), then the sections that run outside of the new system."""
        local = (self.t / "sysroot/etc/adjtime").read_text().endswith("LOCAL\n")
        assert self.run("hwclock --systohc " + ("--local" if local else "--utc")).returncode in (0, 1)
        out = ""
        for options, script in sections(self.text, "post"):
            if "--nochroot" in options:
                r = self.run(script)
                assert r.returncode == 0 and "--erroronfail" not in options, (options, r.stderr)                          # a wrong clock never stops an installation
                out += r.stdout + r.stderr
                if log := re.search(r"--log=/mnt/sysroot/(\S+)", options):                                              # Anaconda writes the output there
                    (self.t / "sysroot" / log[1]).write_text(r.stdout + r.stderr)
        return out

    def fail(self, after_anacondas_step: bool = True) -> str:
        """A fatal error, or Quit: Anaconda runs the %onerror sections outside the new system (KI-51). AFTER_ANACONDAS_STEP: its own step for the clock has run (hwclock --systohc
        --local or --utc, without a time zone), and then it wrote /etc/adjtime. Otherwise the new system has no /etc/adjtime yet."""
        if after_anacondas_step:
            local = (self.t / "sysroot/etc/adjtime").read_text().endswith("LOCAL\n")
            assert self.run("hwclock --systohc " + ("--local" if local else "--utc")).returncode in (0, 1)
        else:
            (self.t / "sysroot/etc/adjtime").unlink()
        return self.errors()

    def errors(self) -> str:
        """Anaconda's %onerror sections, as they are, outside the new system."""
        out = ""
        for options, script in sections(self.text, "onerror"):
            r = self.run(script)
            assert r.returncode == 0 and "--erroronfail" not in options, (options, r.stderr)                              # a wrong clock never stops anything
            out += r.stdout + r.stderr
        return out

    def chip(self) -> int:
        """What the chip says, as seconds since 1970 if it were UTC, minus the real time: 0 = the chip is in UTC, -21600 or -18000 = it is in Chicago's time."""
        said = " ".join((self.t / "rtc0" / f).read_text().strip() for f in ("date", "time"))
        return round((int(subprocess.run(["date", "-u", "-d", said, "+%s"], capture_output=True, text=True, check=True).stdout) - time.time()) / 60) * 60

    def log(self) -> str:
        return (self.t / "log").read_text()


def chicago() -> int:
    r = subprocess.run(["date", "+%::z"], capture_output=True, text=True, check=True, env={"TZ": f":{CHICAGO}", "PATH": "/usr/bin:/bin"}).stdout.strip()
    h, m, _ = map(int, r[1:].split(":"))
    return (-1 if r[0] == "-" else 1) * (h * 3600 + m * 60)


needs_zones = pytest.mark.skipif(not CHICAGO.exists(), reason="needs the time zones of the system (tzdata)")


@needs_zones
@pytest.mark.parametrize("kind", ["interactive", "unattended"])
def test_windows_finds_its_local_time_in_the_chip_after_an_installation_with_network(tmp_path, kind):
    """E-064: the chip was in UTC, while /etc/adjtime said LOCAL. The kernel's sync mode is on here, and it writes UTC over everything until the clock has been set once."""
    pc = Pc(tmp_path, kickstart(tmp_path, kind), windows=True)
    pc.start()
    (tmp_path / "chronyd").write_text("Normal")
    (tmp_path / "synced").touch()
    said = pc.finish()
    assert pc.chip() == chicago() != 0, said
    assert "it comes from the network" in said and "as the new system expects it" in said and "America/Chicago" in said
    assert not (tmp_path / "chronyd").exists() and not (tmp_path / "synced").exists()                                    # nobody writes the chip afterward
    logs = [re.search(r"--log=\S*/([\w-]+)\.log", options)[1] for options, _ in sections(pc.text, "post")]
    assert logs.index("tgos-ks-clock") < logs.index("tgos-ks-protected-kargs")                                           # a section that stops the installation finds the chip right already
    assert re.search(r"(?s)stop chronyd.*date -s.*hwclock TZ=:\S+/etc/localtime ", pc.log())                             # in this order


@needs_zones
def test_without_windows_the_chip_is_in_utc(tmp_path):
    pc = Pc(tmp_path, kickstart(tmp_path, "interactive"), windows=False)
    pc.start()
    (tmp_path / "chronyd").write_text("Normal")
    (tmp_path / "synced").touch()
    said = pc.finish()
    assert pc.chip() == 0 and "for UTC" in said and "as the new system expects it" in said


@needs_zones
@pytest.mark.parametrize("new_medium", [False, True])
def test_with_windows_and_without_network_the_chip_goes_on_as_windows_left_it(tmp_path, new_medium):
    """Nobody knows the right time then: the installer's clock is the chip's local time, taken for UTC. Written "as local time" it would be wrong twice. And with a medium that is only some
    hours old, Anaconda thinks that the clock is too old and puts it forward to the time when the medium was made."""
    pc = Pc(tmp_path, kickstart(tmp_path, "interactive"), windows=True)
    pc.set_clock(chicago())                                                                                              # the kernel has read the chip
    pc.start()
    (tmp_path / "chronyd").write_text("Not synchronised")
    if new_medium:
        made = time.time() - 7200
        os.utime(tmp_path / "buildstamp", (1, made))
        pc.set_clock(-7200 + UPTIME - 90)                                                                                # Anaconda did it when the PC had been on for 90 seconds
    said = pc.finish()
    assert pc.chip() == chicago() and "nobody knows" in said and "as the new system expects it" in said, said


@needs_zones
def test_a_clock_that_was_set_by_hand_counts_as_right(tmp_path):
    pc = Pc(tmp_path, kickstart(tmp_path, "interactive"), windows=True)
    pc.set_clock(chicago())
    pc.start()
    pc.set_clock(0)
    said = pc.finish()
    assert pc.chip() == chicago() and "somebody has set it" in said


@needs_zones
def test_a_chip_that_cannot_be_set_does_not_stop_the_installation(tmp_path):
    pc = Pc(tmp_path, kickstart(tmp_path, "interactive"), windows=True)
    pc.start()
    (tmp_path / "chronyd").write_text("Normal")
    pc.run("hwclock --systohc --utc")
    (tmp_path / "broken-chip").touch()
    said = pc.finish()
    assert "WARNING: the clock chip could not be set" in said and "ioctl(RTC_SET_TIME) failed" in said


# --- KI-51: an installation that stops between Anaconda's step for the clock and TGOS's -------------------------------------------------------------------------------------

def onerror_and_post(text: str) -> tuple[list[tuple[str, str]], str]:
    clock = [script for options, script in sections(text, "post") if "tgos-ks-clock.log" in options]
    assert len(clock) == 1
    return sections(text, "onerror"), clock[0]


@pytest.mark.parametrize("kind", ["interactive", "unattended"])
def test_the_error_section_runs_the_clock_section_line_for_line_after_its_check(tmp_path, kind):
    """Anaconda runs %onerror outside the new system; pykickstart's %onerror knows --log, --interpreter and --erroronfail, no --nochroot (a kickstart with it does not parse)."""
    onerror, post = onerror_and_post(kickstart(tmp_path, kind))
    assert [o for o, _ in onerror if "tgos-ks-clock" in o] == ["--log=/tmp/tgos-ks-clock-onerror.log"]
    script = next(s for o, s in onerror if "tgos-ks-clock" in o)
    *checks, rest = script.split("\n", 3)
    assert rest == post                                                                                                  # one code for the chip, not two
    assert checks == ['[[ "$(sed -n 3p /mnt/sysroot/etc/adjtime 2>/dev/null)" == LOCAL ]] || { echo "TGOS: the new system does not take the clock chip for local time: '
                      'the chip is left as it is"; exit 0; }',
                      '[[ ! -e /mnt/sysroot/root/tgos-ks-clock.log && ! -e /run/tgos-clock-onerror-ran ]] || { echo "TGOS: the clock section has run already: the chip is '
                      'left as it is"; exit 0; }',
                      "echo >/run/tgos-clock-onerror-ran"]


@pytest.mark.parametrize("kind", ["interactive", "unattended"])
def test_pykickstart_reads_the_error_section_as_anaconda_runs_it(tmp_path, kind):
    """Outside the new system, never fatal, its log in the installer. pykickstart is not needed for the other tests; the lab has it (lab/image-inspect.sh)."""
    parser = pytest.importorskip("pykickstart.parser")
    version = pytest.importorskip("pykickstart.version")
    constants = pytest.importorskip("pykickstart.constants")
    handler = version.makeVersion()
    parser.KickstartParser(handler, followIncludes=False).readKickstartFromString(kickstart(tmp_path, kind))
    clock = [s for s in handler.scripts if s.type == constants.KS_SCRIPT_ONERROR and s.logfile == "/tmp/tgos-ks-clock-onerror.log"]
    assert len(clock) == 1 and not clock[0].inChroot and not clock[0].errorOnFail and clock[0].interp == "/bin/sh"


@needs_zones
@pytest.mark.parametrize("kind", ["interactive", "unattended"])
@pytest.mark.parametrize("network", [True, False])
def test_windows_finds_its_local_time_in_the_chip_after_an_installation_that_stopped(tmp_path, network, kind):
    """KI-51: the installation stops after Anaconda's own step for the clock, which left UTC in the chip, and before TGOS's clock section. (The lab's automatic
    installation says LOCAL itself, `timezone Europe/Berlin` without --utc: Anaconda looks for no Windows there.)"""
    pc = Pc(tmp_path, kickstart(tmp_path, kind), windows=True)
    pc.set_clock(0 if network else chicago())                                                                            # without network: the kernel has read the chip
    pc.start()
    (tmp_path / "chronyd").write_text("Normal" if network else "Not synchronised")
    (tmp_path / "synced").touch()
    said = pc.fail()
    assert pc.chip() == chicago() != 0, said
    assert ("it comes from the network" if network else "nobody knows") in said and "as the new system expects it" in said
    assert not (tmp_path / "chronyd").exists() and not (tmp_path / "synced").exists()
    log = pc.log()
    assert pc.errors() == "TGOS: the clock section has run already: the chip is left as it is\n" and pc.log() == log     # Anaconda may run it twice
    assert pc.chip() == chicago()


@needs_zones
def test_an_error_before_anacondas_step_or_quitting_the_installer_leaves_the_chip_alone(tmp_path):
    """Nobody has written the chip then: Windows' local time is in it. Written now, it would get the installer's idea of the time, which is that local time taken for UTC."""
    pc = Pc(tmp_path, kickstart(tmp_path, "interactive"), windows=True)
    pc.set_clock(chicago())
    pc.start()
    (tmp_path / "chronyd").write_text("Normal")
    said = pc.fail(after_anacondas_step=False)
    assert "the chip is left as it is" in said and not (tmp_path / "rtc0/date").exists()
    assert not (tmp_path / "log").exists() and (tmp_path / "chronyd").exists()                                          # no hwclock, no date -s, chronyd not stopped


@needs_zones
def test_without_windows_an_error_leaves_anacondas_utc_in_the_chip(tmp_path):
    pc = Pc(tmp_path, kickstart(tmp_path, "interactive"), windows=False)
    pc.start()
    (tmp_path / "chronyd").write_text("Normal")
    said = pc.fail()
    assert pc.chip() == 0 and "the chip is left as it is" in said and "date -s" not in pc.log()


@needs_zones
@pytest.mark.parametrize("network", [True, False])
def test_an_error_after_the_clock_section_leaves_the_chip_alone(tmp_path, network):
    """A later section stops the installation (protected-kargs.ks is --erroronfail). Run again without chronyd, the clock section could take a clock that came from the network
    for one that nobody knows, and write UTC over the right time."""
    pc = Pc(tmp_path, kickstart(tmp_path, "interactive"), windows=True)
    pc.set_clock(0 if network else chicago())
    pc.start()
    (tmp_path / "chronyd").write_text("Normal" if network else "Not synchronised")
    pc.finish()
    assert pc.chip() == chicago()
    log = pc.log()
    said = pc.errors()
    assert pc.chip() == chicago() and said == "TGOS: the clock section has run already: the chip is left as it is\n" and pc.log() == log


@needs_zones
def test_a_chip_that_cannot_be_set_does_not_make_the_error_worse(tmp_path):
    pc = Pc(tmp_path, kickstart(tmp_path, "interactive"), windows=True)
    pc.start()
    (tmp_path / "chronyd").write_text("Normal")
    (tmp_path / "broken-chip").touch()
    said = pc.fail()
    assert "WARNING: the clock chip could not be set" in said


@pytest.mark.parametrize("args,refused", [
    ("--noadjfile --localtime --systohc", ""), ("--systohc --local", ""), ("--systohc --utc", ""), ("-w -l --noadjfile", ""), ("--systohc --localtim --noadjfile", ""),
    ("--noadjfile --systohc", "With --noadjfile, you must specify either --utc or --localtime"),
    ("--systohc --utc --localtime", "mutually exclusive arguments: --localtime --utc"),
    ("--systohc --hctosys --utc", "mutually exclusive arguments: "),
    ("--noadjfile --utc --adjfile=/etc/adjtime --systohc", "mutually exclusive arguments: --adjfile --noadjfile"),
    ("--noadjfile --utc --update-drift --systohc", "mutually exclusive arguments: --noadjfile --update-drift"),
    ("--systohc --u", "option '--u' is ambiguous"), ("--systohc --bogus", "unrecognized option '--bogus'"), ("--systohc systohc", "too many arguments given"),
])
def test_the_stand_in_for_hwclock_refuses_what_util_linux_refuses(tmp_path, args, refused):
    """The stand-in once wrote the chip whatever it was given. A clock section without --localtime then passed every test, although the real hwclock refuses that call and leaves
    UTC in the chip (installer tester F1). What util-linux 2.39.3 says to each call: evidence/fixes/real-pc/installer/fixes/hwclock-util-linux.txt."""
    pc = Pc(tmp_path, "", windows=True)
    r = pc.run("TZ=:/usr/share/zoneinfo/America/Chicago hwclock " + args)
    assert (r.returncode, refused in r.stderr) == ((1, True) if refused else (0, True)) and bool(r.stderr) == bool(refused), r.stderr
    assert (tmp_path / "rtc0/date").exists() is not bool(refused)                                                        # a refused call never writes the chip


@pytest.mark.parametrize("kind", ["interactive", "unattended"])
def test_the_kernel_stays_out_of_the_chip_from_the_start_on(tmp_path, kind):
    """Starting the installer and quitting it changed Windows' clock: the kernel wrote UTC as soon as chronyd had an answer. chronyd must not switch that on."""
    pc = Pc(tmp_path, kickstart(tmp_path, kind), windows=True)
    before = (tmp_path / "etc/chrony.conf").read_text()
    pc.start()
    after = (tmp_path / "etc/chrony.conf").read_text()
    assert not re.search(r"(?m)^\s*rtcsync", after) and "\nmakestep 1.0 -1\n" in after
    assert after.replace("#rtcsync", "rtcsync").replace("makestep 1.0 -1", "makestep 1.0 3") == before                   # and nothing else changes
    (tmp_path / "etc/chrony.conf").unlink()
    pc.start()                                                                                                           # no such file: the installer starts all the same


# --- the key as a file on the EFI partition ---------------------------------------------------------------------------------------------------------------------------------

def key_file(tmp: Path, mounted=True) -> tuple[subprocess.CompletedProcess, Path]:
    """Runs the sections of the interactive installer that have to do with the file."""
    efi = tmp / "boot/efi"
    efi.mkdir(parents=True, exist_ok=True)
    (tmp / "bin").mkdir(exist_ok=True)
    (tmp / "bin/mountpoint").write_text(f"#!/bin/sh\n[ \"$*\" = '-q {efi}' ] && exit {0 if mounted else 32}\necho unexpected; exit 99\n")
    (tmp / "bin/mountpoint").chmod(0o755)
    found = [(o, s) for o, s in sections(kickstart(tmp, "interactive"), "post") if "TGOS-KERNEL-KEY.cer" in s]
    assert len(found) == 1 and "--erroronfail" not in found[0][0] and "--nochroot" not in found[0][0]
    script = found[0][1].replace("/etc/pki/akmods/certs", str(tmp)).replace("/boot/efi", str(efi))
    return subprocess.run(["sh", "-c", script], capture_output=True, text=True, env={"PATH": f"{tmp}/bin:/usr/bin:/bin"}), efi / "TGOS-KERNEL-KEY.cer"


def test_the_kernel_key_lies_on_the_efi_partition(tmp_path):
    (tmp_path / "akmods-ublue.der").write_bytes(b"\x30\x82certificate")
    for before in (None, b"an older key", b"\x30\x82certificate"):
        f = tmp_path / "boot/efi/TGOS-KERNEL-KEY.cer"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.unlink(missing_ok=True)
        if before is not None:
            f.write_bytes(before)
            os.utime(f, (1, 1))
        r, _ = key_file(tmp_path)
        assert r.returncode == 0 and f.read_bytes() == b"\x30\x82certificate" and "is on the EFI partition as TGOS-KERNEL-KEY.cer" in r.stdout, r.stderr
        assert [p.name for p in f.parent.iterdir()] == [f.name]                                                          # no temporary file is left
        assert (f.stat().st_mtime == 1) is (before == b"\x30\x82certificate")                                            # the right file is not written again


def test_a_missing_key_or_efi_partition_only_gives_a_message(tmp_path):
    r, f = key_file(tmp_path)
    assert r.returncode == 0 and "WARNING" in r.stdout and not f.exists()
    (tmp_path / "akmods-ublue.der").write_bytes(b"key")
    r, f = key_file(tmp_path, mounted=False)
    assert r.returncode == 0 and "no EFI partition" in r.stdout and not f.exists()                                       # not into the folder below the mount point


def test_a_file_that_is_not_the_key_does_not_stay_when_the_copy_fails(tmp_path):
    """A full or read-only EFI partition: the copy fails. A file under the key's name that is not the key would stay and be offered as the key, and the guide sends people to enroll
    exactly that file. It is removed, and only it: the partition is shared with Windows (installer tester F4). The same on a real FAT32 file system:
    evidence/fixes/real-pc/installer/fixes/f4-keyfile-attacks.txt."""
    key, other = b"\x30\x82certificate", b"an older key"
    (tmp_path / "akmods-ublue.der").write_bytes(key)
    efi = tmp_path / "boot/efi"
    windows = {"EFI/Microsoft/Boot/bootmgfw.efi": b"Windows", "EFI/Boot/bootx64.efi": b"fallback", "OTHER.cer": b"another key", "TGOS-KERNEL-KEY.cer.txt": b"a note"}
    for name, data in windows.items():
        (efi / name).parent.mkdir(parents=True, exist_ok=True)
        (efi / name).write_bytes(data)
    (tmp_path / "bin").mkdir()
    f = efi / "TGOS-KERNEL-KEY.cer"

    def run(fails: str, before: bytes | str | None, have_key: bool = True) -> str:
        for tool in ("cp", "mv"):
            (tmp_path / "bin" / tool).unlink(missing_ok=True)
        (tmp_path / "bin" / fails).write_text(f"#!/bin/sh\necho \"{fails}: error writing: No space left on device\" >&2\nexit 1\n")
        (tmp_path / "bin" / fails).chmod(0o755)
        if f.is_dir():
            shutil.rmtree(f)
        f.unlink(missing_ok=True)
        if before == "a folder":
            f.mkdir()
            (f / "inside").write_bytes(b"x")
        elif before is not None:
            f.write_bytes(before)
        (tmp_path / "akmods-ublue.der").write_bytes(key) if have_key else (tmp_path / "akmods-ublue.der").unlink(missing_ok=True)
        r, _ = key_file(tmp_path)
        assert r.returncode == 0 and not (efi / "TGOS-KERNEL-KEY.cer.new").exists(), r.stderr
        assert all((efi / name).read_bytes() == data for name, data in windows.items())                                   # nothing else is touched
        assert sorted(p.name for p in efi.iterdir()) == sorted({"EFI", "OTHER.cer", "TGOS-KERNEL-KEY.cer.txt"} | ({f.name} if f.exists() else set()))
        return r.stdout
    for fails in ("cp", "mv"):
        said = run(fails, other)
        assert not f.exists() and "WARNING: the kernel key could not be copied" in said and "removed TGOS-KERNEL-KEY.cer" in said, said
        said = run(fails, None)
        assert not f.exists() and "WARNING" in said and "removed" not in said
    said = run("cp", key)                                                                                                # the right file is there: nothing to copy
    assert f.read_bytes() == key and "WARNING" not in said
    said = run("cp", other, have_key=False)                                                                              # without the key nobody knows which is right
    assert f.read_bytes() == other and "removed" not in said
    said = run("cp", "a folder")                                                                                         # not a file: left as it is
    assert (f / "inside").read_bytes() == b"x" and "removed" not in said


def test_the_lab_install_test_shows_what_the_clock_and_key_file_sections_did(tmp_path):
    """A release run must leave a record of the clock chip and of the key file (installer tester F5): the install test prints both logs of the installed system and the file itself."""
    text = (REPO / "lab/image-install-test.sh").read_text()
    step = text[text.index('step "what the installer produced"'):text.index('step "where the installed system gets its updates from"')]
    logs = {m[1] for options, _ in sections(kickstart(tmp_path, "unattended"), "post") if (m := re.search(r"--log=(?:/mnt/sysroot)?/root/([\w-]+\.log)", options))}
    assert {"tgos-ks-clock.log", "tgos-ks-key-file.log"} <= logs                                                         # both sections run on the lab's ISO too
    for name in ("tgos-ks-clock.log", "tgos-ks-key-file.log", "tgos-ks-mok.log"):
        assert f"/root/{name}" in step, name
    assert "ls -l /boot/efi/TGOS-KERNEL-KEY.cer" in step and "cmp /etc/pki/akmods/certs/akmods-ublue.der /boot/efi/TGOS-KERNEL-KEY.cer" in step


def test_the_stock_bazzite_of_the_lab_gets_only_the_lab_login_and_the_mok_step(tmp_path):
    """lab/image-iso.sh --stock (lab/bazzite-switch-test.sh, E-136): a Bazzite as its own installer leaves it, with none of TGOS's fragments."""
    ks = kickstart(tmp_path, "unattended", stock=True)
    posts = sections(ks, "post")
    assert [o for o, _ in posts] == ["--erroronfail --log=/root/tgos-ks-post.log", "--erroronfail --log=/root/tgos-ks-mok.log"]
    assert "printf 'universalblue\\nuniversalblue\\n' | mokutil --import \"$KEY\"" in posts[1][1]
    assert "sshkey --username=tgos" in ks and "xconfig" not in ks and "TGOS-KERNEL-KEY.cer" not in ks
    for fragment in ("clock.ks", "shared-efi.ks", "protected-kargs.ks", "update-source.ks"):                              # none of TGOS's own fragments
        first = next(l for l in (KS / fragment).read_text().splitlines() if l.startswith("%"))
        assert first not in ks, fragment
    (tmp_path / "whole").mkdir()
    whole = kickstart(tmp_path / "whole", "unattended")
    assert len(sections(whole, "post")) > 2 and "TGOS-KERNEL-KEY.cer" in whole                                          # without --stock: all of them, as before


# --- the desktop ------------------------------------------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("kind", ["interactive", "unattended"])
def test_the_new_system_starts_its_desktop_also_after_an_installation_in_text_mode(tmp_path, kind):
    """Anaconda gives a system that was installed in text mode or over RDP a text login, unless the kickstart asks for the desktop."""
    commands = [c for c in re.sub(r"(?ms)^%(pre|pre-install|post|onerror)\b.*?^%end$", "", kickstart(tmp_path, kind)).splitlines() if c and not c.startswith("#")]
    assert commands.count("xconfig --startxonboot") == 1 and "skipx" not in commands
    assert kind == "unattended" or len(commands) == 1                                                                    # the interactive installer gets no other answer from us


# --- a user needs a password ------------------------------------------------------------------------------------------------------------------------------------------------

def test_no_user_without_a_password():
    """With "empty" in the rule for users, Anaconda's page has a switch for an administrator without a password, and the first person on a real PC could have used it."""
    c = configparser.ConfigParser()
    files = sorted((PRODUCT / "etc/anaconda/conf.d").iterdir())
    assert [f.suffix for f in files] == [".conf"] and c.read(files)                                                      # Anaconda reads only *.conf
    rules = dict(re.fullmatch(r"(\w+) \((.*)\)", line).groups() for line in c["User Interface"]["password_policies"].strip().splitlines())
    assert set(rules) == {"root", "user", "luks"}                                                                        # the line replaces Anaconda's as a whole: a missing name would have no rule
    for words in rules.values():
        assert re.fullmatch(r"quality \d+, length (\d+)", words) and int(words.rsplit(" ", 1)[1]) >= 6, words


# --- a login name that the system uses itself -------------------------------------------------------------------------------------------------------------------------------

TAKEN = PRODUCT / "usr/share/anaconda/tgos-taken-names.txt"


def test_the_list_of_taken_names_can_be_made_into_folders():
    """The defaults of the installer make a folder of each name, because Anaconda refuses a login name that is a folder in "/" of the installer (test_interactive_iso.py runs that part)."""
    names = TAKEN.read_text().splitlines()
    assert names == sorted(set(names)) and all(re.fullmatch(r"[a-z_][a-z0-9_-]*", name) for name in names)
    assert {"power", "video", "users", "wheel", "games", "input", "root"} <= set(names)


@pytest.mark.parametrize("new, says", [("", None), ("newgroup:x:980:\nnewer:x:981:\n", "newer newgroup"), ("newgroup:x:980:\n", "newgroup"), ("power2:x:980:\nvideo:x:39:\n", "power2")])
def test_the_build_stops_when_the_system_uses_a_name_that_the_list_lacks(tmp_path, new, says):
    part = re.search(r"\n# --- 8c\..*?exit 1; \}\n", (REPO / "image/build/build.sh").read_text(), re.S)[0]
    files = {"/usr/lib/passwd": "power:x:900:900::/:/usr/sbin/nologin\n", "/usr/lib/group": "power:x:900:\nvideo:x:39:\n" + new, "/etc/passwd": "root:x:0:0::/root:/bin/bash\n", "/etc/group": "wheel:x:10:\n"}
    for name, text in files.items():
        assert part.count(name) == 1
        (tmp_path / name.replace("/", "_")).write_text(text)
        part = part.replace(name, str(tmp_path / name.replace("/", "_")))
    r = subprocess.run(["bash", "-euo", "pipefail", "-c", part.replace("/ctx/", f"{REPO}/") + "echo goes on"], capture_output=True, text=True)
    assert (r.returncode, r.stdout) == ((1, "") if says else (0, "goes on\n")) and r.stderr.rstrip().endswith(f"image: {says}" if says else "")


# --- too little room --------------------------------------------------------------------------------------------------------------------------------------------------------

def test_too_little_room_is_refused_before_anything_is_written():
    """Anaconda alone asks for 500 MB: with a gap of 5 GB it changed the disk and stopped when it was full. One number makes its check before the installation an error, the other a warning."""
    c = configparser.ConfigParser()
    assert c.read(PRODUCT / "etc/anaconda/conf.d/90-tgos.conf")
    error, warning = (dict(line.split(maxsplit=1) for line in c["Storage Constraints"][f"{x}_partition_sizes"].strip().splitlines()) for x in ("req", "min"))      # as Anaconda 45.30 reads it: storage_constraints.py
    assert error == {"/": "27.5 GiB", "/boot": "700 MiB"}                                                                                      # a separate /home may have any size
    assert warning == {"/": "40 GiB", "/usr": "250 MiB", "/tmp": "50  MiB", "/var": "384 MiB", "/home": "100 MiB", "/boot": "1 GiB", "/boot/efi": "500 MiB"}      # but for the first, 45.30's own anaconda.conf
    beside = 600 / 1024 + 2                                                                                              # GiB for /boot/efi and /boot at most (Anaconda's platform.py)
    assert 64e9 / 2**30 - beside > 40 + 10 and 32e9 / 2**30 - beside < 27.5 < 30e9 / 2**30                                                # a "64 GB" disk (58 to 59.6 GiB) is large enough as a whole, a "32 GB" one is not
    lab = (REPO / "lab/install-cases.py").read_text(encoding="utf-8")
    assert int(re.search(r"^SIZE = (\d+)", lab, re.M)[1]) - beside > 40                                                  # the lab installs from the same medium
    own = re.search(r'first = KEEP\.format\((?:"[^"]*", ){3}"--size=(\d+)"', lab)                                       # with a /home of its own, then once more over itself
    assert int(own[1]) >= 27.5 * 1024


# --- the pages that tell what the blue screen will ask ----------------------------------------------------------------------------------------------------------------------

def load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    with mock.patch.object(sys, "dont_write_bytecode", True):
        spec.loader.exec_module(module)
    return module


@pytest.fixture
def facts():
    return load(ADDON / "kernel_key.py", "facts")


def test_the_page_names_the_password_that_the_installer_gives(facts):
    given = re.findall(r"printf '(\w+)\\n(\w+)\\n' \| mokutil --import", (KS / "interactive.ks").read_text(encoding="utf-8"))
    assert given == [(facts.PASSWORD, facts.PASSWORD)] and ("Password:", facts.PASSWORD) in facts.STEPS
    guide = [line for line in (REPO / "docs/install-and-recovery.md").read_text(encoding="utf-8").splitlines() if line.lstrip().startswith("| ")]
    for says, answer in facts.STEPS:                                                                                     # the guide has the same table
        assert any(f"| {says} |" in line and f"**{answer}**" in line.replace("`", "") for line in guide), (says, answer)


def test_the_page_comes_only_if_our_key_waits_for_an_answer(facts, tmp_path):
    root, efi = tmp_path / "sysroot", tmp_path / "efivars"
    (root / facts.KEY).parent.mkdir(parents=True)
    efi.mkdir()
    queued = lambda: facts.key_is_queued(str(root), str(efi))                                                            # noqa: E731
    assert not queued()                                                                                                  # no request, no key
    (efi / facts.MOK_NEW).write_bytes(b"\x07\0\0\0" + b"\xa1Y\xc0\xa5" + b"somebody else's certificate")
    assert not queued()                                                                                                  # a request, but the key cannot be read
    (root / facts.KEY).write_bytes(b"\x30\x82 the kernel key")
    assert not queued()                                                                                                  # another key waits, with a password that we do not know
    (efi / facts.MOK_NEW).write_bytes(b"\x07\0\0\0" + b"\xa1Y\xc0\xa5" + b"\x30\x82 the kernel key")
    assert queued()
    assert not facts.secure_boot(str(efi)) and not facts.secure_boot_off(str(efi))                                       # no variable: nothing is said
    for value, on, off in ((b"\x06\0\0\0\x01", True, False), (b"\x06\0\0\0\x00", False, True), (b"", False, False), (b"\x06\0\0\0", False, False)):
        (efi / facts.SECURE_BOOT).write_bytes(value)
        assert facts.secure_boot(str(efi)) is on and facts.secure_boot_off(str(efi)) is off, value


def in_order(words: str) -> bool:
    """Guide section 7.2's order, word for word where it counts: the key first (with the password it asks for), then the blue screen, then Secure Boot on
    in firmware setup, saved. The other order keeps TGOS from starting."""
    marks = ("ujust enroll-secure-boot-key (it asks for your password)", "Restart. A blue screen", "systemctl reboot --firmware-setup", "Turn Secure Boot on there, and save")
    at = [words.find(m) for m in marks]
    return -1 not in at and at == sorted(at)


class Anaconda:
    """Stand-ins for what the pages import. Anaconda's own way through its pages is in ui/gui/__init__.py: it takes "continue-clicked" only from the page that it shows."""

    def __init__(self, facts, automatic=False):
        self.timers, self.idle = {}, []
        self.window, self.builder = mock.Mock(), mock.Mock()
        self.flags = types.SimpleNamespace(automatedInstall=automatic, ksprompt=True)
        self.gtk = mock.MagicMock()
        glib = types.SimpleNamespace(SOURCE_REMOVE=False, idle_add=self.idle.append, timeout_add_seconds=self.timers.__setitem__)
        outer = self

        class StandaloneSpoke:
            window, builder, main_window = outer.window, outer.builder, mock.Mock(get_size=lambda: (1920, 1080))

            def __init__(self, *args):
                self.closed, self.drawn = False, 0

            def initialize(self):
                pass

            def refresh(self, args=None):
                pass

            def close(self):
                self.closed = True

            def show_all(self):
                self.drawn += 1
        self.modules = modules = {"gi": types.SimpleNamespace(require_version=lambda *a: None), "gi.repository": types.SimpleNamespace(GLib=glib, Gtk=self.gtk, Gdk=mock.MagicMock()),
                   "org_tgos_kernel_key": types.SimpleNamespace(kernel_key=facts), "pyanaconda.anaconda_loggers": types.SimpleNamespace(get_module_logger=mock.Mock()),
                   "pyanaconda.flags": types.SimpleNamespace(flags=self.flags), "pyanaconda.ui.gui.utils": types.SimpleNamespace(really_hide=mock.Mock())}
        for ui in ("gui", "tui"):
            modules |= {f"pyanaconda.ui.{ui}.hubs.summary": types.SimpleNamespace(SummaryHub="hub"),
                        f"pyanaconda.ui.{ui}.spokes": types.SimpleNamespace(StandaloneSpoke=StandaloneSpoke, StandaloneTUISpoke=StandaloneSpoke)}
        self.users, self.saved, self.typed = [], [], []
        dialog = lambda title, policy: mock.Mock(run=lambda: self.typed.pop(0))                                          # noqa: E731
        states = {name: name for name in ("PROCESSED", "PROCESSED_AND_CLOSE", "PROCESSED_AND_REDRAW", "DISCARDED")}
        modules |= {"simpleline.render.prompt": types.SimpleNamespace(Prompt=mock.Mock(ENTER="ENTER", QUIT="q", side_effect=lambda text: text)),
                    "simpleline.render.screen": types.SimpleNamespace(InputState=types.SimpleNamespace(**states)),
                    "simpleline.render.widgets": types.SimpleNamespace(TextWidget=lambda text: text),
                    "pyanaconda.core.constants": types.SimpleNamespace(PASSWORD_POLICY_USER="user"),
                    "pyanaconda.modules.common.constants.services": types.SimpleNamespace(USERS=mock.Mock()),
                    "pyanaconda.ui.lib.users": types.SimpleNamespace(get_user_list=lambda proxy: self.users, set_user_list=lambda proxy, users: self.saved.append(users)),
                    "pyanaconda.ui.tui.tuiobject": types.SimpleNamespace(PasswordDialog=dialog)}

    def page(self, ui: str, file: Path | None = None):
        with mock.patch.dict(sys.modules, self.modules):
            return load(file or ADDON / ui / "spokes/kernel_key.py", f"{ui}_page")


@pytest.mark.parametrize("queued, off, fault, shown", [(True, False, False, "question"), (False, False, False, None), (True, False, True, None),
                                                       (True, True, False, "question"), (False, True, False, "off"), (False, True, True, None)])
def test_the_page_never_holds_up_a_finished_installation(facts, monkeypatch, queued, off, fault, shown):
    """Shown: it goes on by itself after a while. Not shown (no request and Secure Boot not off, or a fault in the page): it goes on at once, but not before Anaconda has made it the
    current page. With Secure Boot off (no request then), the page says how to turn it on without locking TGOS out (E-137)."""
    monkeypatch.setattr(facts, "key_is_queued", lambda: queued)
    monkeypatch.setattr(facts, "secure_boot_off", lambda: off)
    a = Anaconda(facts)
    module = a.page("gui")
    page = module.KernelKeySpoke(None, None, None)
    if fault:
        monkeypatch.setattr(a.gtk, "Grid", mock.Mock(side_effect=RuntimeError("no such widget")))
    page.initialize()
    page.refresh()
    assert a.window.emit.mock_calls == []
    if shown:
        assert a.window.set_may_continue.mock_calls == [mock.call(False)]                                                # a double click on "Reboot System" does not jump over the page
        assert a.idle == [] and sorted(a.timers) == [module.SECONDS, module.MINUTES * 60] and 2 <= module.SECONDS <= 10 and 10 <= module.MINUTES <= 60
        assert a.timers[module.SECONDS]() is False and a.window.set_may_continue.call_args == mock.call(True)
        words = " ".join(c.kwargs["label"] for c in a.gtk.Label.call_args_list)
        assert all(says in words and answer in words for says, answer in facts.STEPS) and facts.HOW in words
        title = a.window.set_property.call_args.args
        if shown == "off":
            assert title == ("window-name", facts.OFF_TITLE) and facts.OFF_INTRO in words and facts.OFF_BITLOCKER in words and "take photos of the whole page" in words       # it is longer than the screen
            assert all(f"{n}. {step}" in words for n, step in enumerate(facts.OFF_STEPS, 1))
            assert in_order(words)
        else:
            assert title == ("window-name", "ONE QUESTION AFTER THE RESTART") and facts.OFF_INTRO not in words
        leave = a.timers[module.MINUTES * 60]
    else:
        assert a.timers == {} and len(a.idle) == 1
        leave = a.idle[0]
    a.window.reset_mock()
    assert leave() is False                                                                                              # once, not again and again
    assert a.window.mock_calls == [mock.call.set_may_continue(True), mock.call.emit("continue-clicked")]


def test_the_page_comes_after_the_installation_and_its_layout_has_what_the_code_uses(facts):
    page = Anaconda(facts).page("gui").KernelKeySpoke
    assert page.postForHub == "hub" and page.priority > 0                                                                # Anaconda's page with "Reboot System" has 0
    assert not Anaconda(facts, automatic=True).page("gui").KernelKeySpoke.postForHub                                     # a kickstart file answers everything: nobody is there
    tree = ET.parse(ADDON / "gui/spokes" / page.uiFile)
    ids = {o.get("id"): o.get("class") for o in tree.iter("object")}
    assert ids[page.mainWidgetName] == "AnacondaStandaloneWindow" and page.builderObjects == [page.mainWidgetName]
    used = re.findall(r'get_object\("([^"]+)"\)', (ADDON / "gui/spokes/kernel_key.py").read_text(encoding="utf-8"))
    assert used and all(i in ids for i in used)
    name = next(o for o in tree.iter("object") if o.get("id") == used[0]).findtext("property[@name='name']")
    assert name and f"#{name} label" in (ADDON / "gui/spokes/kernel_key.py").read_text(encoding="utf-8")                 # the style sheet finds its box


def test_a_page_longer_than_its_place_scrolls_to_its_last_line(facts, monkeypatch):
    """The page about Secure Boot needs 1050 px of the 800 on a small screen (E-923). Anaconda's window lays it out twice, first wider and so shorter, and GTK then scrolls back
    from the last lines, unless the page keeps its height."""
    tree = ET.parse(ADDON / "gui/spokes/kernel_key.glade")
    scroll = next(o for o in tree.iter("object") if o.get("class") == "GtkScrolledWindow")
    assert {p.get("name"): p.text for p in scroll.findall("property")} == {"can_focus": "True", "hscrollbar_policy": "never", "overlay_scrolling": "False"}
    assert "kernelKey-page" in [o.get("id") for o in scroll.iter("object")] and "kernelKey-scroll" == scroll.get("id") == Anaconda(facts).page("gui").KernelKeySpoke.focusWidgetName
    inside = next(c for c in tree.iter("child") if scroll in c)
    assert {p.get("name"): p.text for p in inside.find("packing")} == {"expand": "True", "fill": "True"}
    monkeypatch.setattr(facts, "key_is_queued", lambda: False)
    monkeypatch.setattr(facts, "secure_boot_off", lambda: True)
    a = Anaconda(facts)
    widgets = {"kernelKey-page": mock.Mock(**{"get_allocated_height.return_value": 1050}), "kernelKey-scroll": mock.Mock()}
    a.builder.get_object = widgets.__getitem__
    a.page("gui").KernelKeySpoke(None, None, None).refresh()
    (signal, scrolled), _ = widgets["kernelKey-scroll"].get_vadjustment().connect.call_args
    assert signal == "value-changed" and widgets["kernelKey-page"].set_size_request.mock_calls == []
    scrolled(mock.Mock())
    assert widgets["kernelKey-page"].set_size_request.mock_calls == [mock.call(-1, 1050)]


@pytest.mark.parametrize("secure_boot, off, automatic, ksprompt, skipped", [(True, False, False, True, False), (False, False, False, True, True), (True, False, True, True, True),
                                                                        (True, False, False, False, True), (False, True, False, True, False), (False, True, True, True, True)])
def test_text_mode_says_it_before_the_installation_and_never_waits_without_a_person(facts, monkeypatch, secure_boot, off, automatic, ksprompt, skipped):
    monkeypatch.setattr(facts, "secure_boot", lambda: secure_boot)
    monkeypatch.setattr(facts, "secure_boot_off", lambda: off)
    a = Anaconda(facts, automatic=automatic)
    a.flags.ksprompt = ksprompt
    page = a.page("tui").KernelKeySpoke(None, None, None)
    assert page.priority < 0 and page.postForHub == "hub"                                                                # Anaconda's page that installs has 0, and nothing follows it
    assert page.completed is skipped
    page.refresh()
    words = a.window.add.call_args.args[0]
    assert all(says in words and answer in words for says, answer in facts.STEPS) and facts.HOW in words
    assert (facts.OFF_INTRO in words and facts.OFF_BITLOCKER in words and page.title == facts.OFF_TITLE.capitalize()) is off
    assert all(f"{n}. {step}" in words for n, step in enumerate(facts.OFF_STEPS, 1)) is off and in_order(words) is off
    assert page.input(None, "") == "PROCESSED_AND_CLOSE" and page.input(None, "q") == "q"                                # "q" leaves the installer, as on Anaconda's pages
    assert page.input(None, "x") == "DISCARDED"                                                                          # no other word starts the installation


def test_text_mode_asks_for_a_missing_password_before_the_installation(facts):
    """Anaconda's text page for the user does not look at our rule: "Use password" can be switched off there, and nobody would ask again."""
    a = Anaconda(facts)
    module = a.page("tui", PASSWORD_PAGE)
    page = module.UserPasswordSpoke(None, None, None)
    assert page.postForHub == "hub" and page.priority < a.page("tui").KernelKeySpoke.priority < 0 and not page.completed
    user = types.SimpleNamespace(name="anna", password="", is_crypted=False)
    a.users = [user]
    page.refresh()
    page.show_all()
    assert page.input_required and not page.closed and page.drawn == 1 and "anna" in a.window.add.call_args.args[0]
    assert page.input(None, "c") == "DISCARDED" and page.input(None, "q") == "q" and user.password == ""                 # no way around the question, only out of the installer
    for typed in (None, ""):                                                                                             # two different words; nothing
        a.typed = [typed]
        assert page.input(None, "") == "PROCESSED_AND_REDRAW" and user.password == "" and not user.is_crypted
        page.refresh()
        assert page.input_required and not page.closed
    a.typed = ["$y$hash"]
    assert page.input(None, "") == "PROCESSED_AND_REDRAW" and a.saved[-1] == [user] and (user.password, user.is_crypted) == ("$y$hash", True)
    page.refresh()
    page.show_all()
    assert page.closed and not page.input_required and page.drawn == 1                                                   # nothing to ask: the page leaves by itself, unseen
    for automatic, ksprompt in ((True, True), (False, False)):                                                           # nobody is there to answer
        a.flags.automatedInstall, a.flags.ksprompt = automatic, ksprompt
        assert page.completed


@pytest.mark.parametrize("missing", ["automatedInstall", "ksprompt", "both"])
def test_a_renamed_anaconda_flag_loses_a_page_not_the_installer(facts, monkeypatch, missing):
    """KI-52: Anaconda catches only ImportError while it loads and sets up the add-ons' pages (pyanaconda/core/util.py). A later Anaconda
    that renamed one of its flags (a dataclass with slots: a missing one raises AttributeError) would stop at its start. The pages about
    the kernel key are then left out; the page for a missing password stays in the list, and leaves by itself when nobody lacks one (D-087)."""
    monkeypatch.setattr(facts, "secure_boot", lambda: True)
    a = Anaconda(facts)
    a.flags = types.SimpleNamespace(**{k: v for k, v in {"automatedInstall": False, "ksprompt": True}.items() if missing not in (k, "both")})
    a.modules["pyanaconda.flags"] = types.SimpleNamespace(flags=a.flags)
    gui = a.page("gui").KernelKeySpoke
    assert gui.postForHub is (None if missing != "ksprompt" else "hub")                                              # ksprompt is not read there
    assert a.page("tui").KernelKeySpoke(None, None, None).completed is True
    page = a.page("tui", PASSWORD_PAGE).UserPasswordSpoke(None, None, None)
    assert page.completed is False
    a.users = [types.SimpleNamespace(name="anna", password="$y$hash", is_crypted=True)]
    page.refresh()
    page.show_all()
    assert page.closed and not page.input_required and page.drawn == 0                                                 # every user has one: unseen
    page = a.page("tui", PASSWORD_PAGE).UserPasswordSpoke(None, None, None)
    a.users = [types.SimpleNamespace(name="ben", password="", is_crypted=False)]
    page.refresh()
    page.show_all()
    assert page.input_required and not page.closed and page.drawn == 1 and "ben" in a.window.add.call_args.args[0]      # one has none: it asks


def test_an_anaconda_without_gtk_3_loses_the_graphical_page_only(facts):
    """Review of E-174, L-2: `gi.require_version` raises ValueError when GTK 3 is missing; Anaconda catches only ImportError there."""
    a = Anaconda(facts)
    def require_version(name, version):
        raise ValueError(f"Namespace {name} not available for version {version}")
    a.modules["gi"] = types.SimpleNamespace(require_version=require_version)
    with pytest.raises(ImportError, match="needs GTK 3"):
        a.page("gui")


def test_a_folder_under_the_key_name_gets_nothing_moved_into_it(tmp_path):
    """A folder named TGOS-KERNEL-KEY.cer on the EFI partition, with cp and mv working: a plain `mv -f` would move the new file INTO the folder and leave
    TGOS-KERNEL-KEY.cer/TGOS-KERNEL-KEY.cer.new on the partition that Windows shares (final review, finding L-1). `mv -T` refuses instead."""
    (tmp_path / "akmods-ublue.der").write_bytes(b"\x30\x82certificate")
    f = tmp_path / "boot/efi/TGOS-KERNEL-KEY.cer"
    f.mkdir(parents=True)
    (f / "inside").write_bytes(b"x")
    r, _ = key_file(tmp_path)
    assert r.returncode == 0 and "WARNING: the kernel key could not be copied" in r.stdout, r.stdout + r.stderr
    assert sorted(p.name for p in f.iterdir()) == ["inside"] and (f / "inside").read_bytes() == b"x"                  # nothing moved into the folder
    assert sorted(p.name for p in f.parent.iterdir()) == ["TGOS-KERNEL-KEY.cer"]                                      # and no temporary file left beside it


@pytest.mark.parametrize("before", [None, b"an older key"], ids=["no-key-file", "an-older-key-file"])
def test_a_folder_under_the_temporary_name_is_left_alone(tmp_path, before):
    """A folder named TGOS-KERNEL-KEY.cer.new on the EFI partition: a plain `cp` copied the key INTO it, and `mv -T` then renamed that folder to the key's
    name, so a folder with a copy inside stood where the key file belongs (second final review, B-3; KI-93). `cp -T` refuses, and the folder stays as it was."""
    (tmp_path / "akmods-ublue.der").write_bytes(b"\x30\x82certificate")
    efi = tmp_path / "boot/efi"
    new = efi / "TGOS-KERNEL-KEY.cer.new"
    new.mkdir(parents=True)
    (new / "inside").write_bytes(b"x")
    f = efi / "TGOS-KERNEL-KEY.cer"
    if before is not None:
        f.write_bytes(before)
    r, _ = key_file(tmp_path)
    assert r.returncode == 0 and "WARNING: the kernel key could not be copied" in r.stdout, r.stdout + r.stderr
    assert new.is_dir() and sorted(p.name for p in new.iterdir()) == ["inside"] and (new / "inside").read_bytes() == b"x"   # nothing written into it
    assert "rm:" not in r.stderr, r.stderr                                                                                # and no complaint about it in the log
    assert not f.exists()                                                                                                  # no folder moved onto the name
    assert ("removed TGOS-KERNEL-KEY.cer" in r.stdout) is (before is not None)                                             # an older key does not stay either
    assert sorted(p.name for p in efi.iterdir()) == ["TGOS-KERNEL-KEY.cer.new"]
