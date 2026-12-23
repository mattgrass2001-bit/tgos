"""KI-348, D-302: "Boot Windows" in Steam may choose the next start without a password, and nothing else over the PC's boot entries.

The build step runs over the base's two files as they are (Bazzite 45.20261221). The program for PCs that have the wide rule already runs over files of the test. What `sudo` itself makes of the
narrow rule is asked of a real `sudo` where the tests run as root, else of `visudo` alone.
"""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
STEP, FILES = REPO / "image/build/boot-windows.py", REPO / "image/files"
PROGRAM, UNIT = FILES / "usr/libexec/tgos/tgos-boot-windows-rule", FILES / "usr/lib/systemd/system/tgos-boot-windows-rule.service"
WIDE = "%wheel ALL=(root) NOPASSWD: /usr/sbin/efibootmgr"
NARROW = WIDE + " ^-n [0-9A-F]{4}$"
RECIPE = f'''# vim: set ft=make :

# Adds a script in Steam to boot Windows which is useful for dual-boot setups
[group("system")]
setup-boot-windows-steam:
    echo "Making efibootmgr -n usable without sudo password"
    echo "{WIDE}" | sudo tee /etc/sudoers.d/efibootmgr-config
    echo "Adding /usr/bin/boot-windows as a Non-steam game"
    touch /tmp/addnonsteamgamefile
    steam "steam://addnonsteamgame/%2Fusr%2Fbin%2Fboot-windows"
'''
BOOTS = '''#!/usr/bin/bash
boot_number=$(echo $(efibootmgr) | grep -Po "(?<=Boot)\\S{4}(?=( |\\* )Windows)" | head -n1)
# Set next boot to be Windows and reboot the machine
sudo efibootmgr -n "${boot_number}" && reboot
'''
VISUDO = shutil.which("visudo", path=os.environ.get("PATH", "") + ":/usr/sbin:/sbin")


def base(tmp_path, recipe=RECIPE, boots=BOOTS, program=None):
    for name, text in (("usr/share/ublue-os/just/86-bazzite-windows.just", recipe), ("usr/bin/boot-windows", boots),
                       ("usr/libexec/tgos/tgos-boot-windows-rule", program or PROGRAM.read_text())):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text)
    ran = subprocess.run([sys.executable, "-I", STEP, "--root", tmp_path], capture_output=True, text=True)
    return ran.returncode, ran.stderr, (tmp_path / "usr/share/ublue-os/just/86-bazzite-windows.just").read_text()


def test_the_recipe_writes_the_narrow_rule_and_keeps_the_rest(tmp_path):
    code, said, recipe = base(tmp_path)
    assert (code, said) == (0, "")
    assert recipe == RECIPE.replace(f'echo "{WIDE}"', f"echo '{NARROW}'").replace("efibootmgr-config\n", "efibootmgr-config\n    sudo chmod 0440 /etc/sudoers.d/efibootmgr-config\n") and "'" not in NARROW and "{{" not in NARROW
    line = next(l for l in recipe.splitlines() if "tee" in l).strip()
    assert subprocess.run(["bash", "-c", line.split(" | ")[0]], capture_output=True, text=True).stdout == NARROW + "\n"                  # nothing is lost to the shell


@pytest.mark.parametrize("change", [
    {"recipe": RECIPE.replace("NOPASSWD: /usr/sbin/efibootmgr", "NOPASSWD: /usr/sbin/efibootmgr, /usr/bin/reboot")}, {"recipe": RECIPE.replace("efibootmgr-config", "boot-windows")},
    {"recipe": RECIPE + '    echo "%wheel ALL=(root) NOPASSWD: /usr/bin/other" | sudo tee /etc/sudoers.d/other\n'}, {"recipe": RECIPE.replace("NOPASSWD", "PASSWD")},
    {"boots": BOOTS.replace("-n ", "--bootnext ")}, {"boots": BOOTS.replace("&& reboot", "-t 0 && reboot")}, {"boots": BOOTS.replace("&& reboot", "&& reboot --force")}, {"program": PROGRAM.read_text().replace("{4}", "+")},
    {"program": PROGRAM.read_text().replace(f"WIDE='{WIDE}'", "WIDE='x'")}])
def test_the_build_stops_at_what_nobody_has_read(tmp_path, change):
    code, said, recipe = base(tmp_path, **change)
    assert code == 1 and said.startswith("boot-windows: ") and NARROW not in recipe


def narrow(tmp_path, text=None, checks="exit 0"):
    """Runs the program for one file; `visudo` is a stand-in that writes down what it was asked."""
    (tmp_path / "bin").mkdir(exist_ok=True)
    (tmp_path / "sudoers.d").mkdir(exist_ok=True)
    (tmp_path / "bin/visudo").write_text(f'#!/bin/bash\necho "$1 $(stat -c %a "$2")" >> {tmp_path}/asked; cat "$2" >> {tmp_path}/asked\n{checks}\n')
    (tmp_path / "bin/visudo").chmod(0o755)
    file = tmp_path / "sudoers.d/efibootmgr-config"
    if text is not None:
        file.write_text(text)
        file.chmod(0o644)
    ran = subprocess.run(["bash", PROGRAM, file], capture_output=True, text=True, env={"PATH": f"{tmp_path}/bin:/usr/bin:/bin"})
    left = [p.name for p in (tmp_path / "sudoers.d").iterdir() if p != file]
    return ran.returncode, file, left


def test_a_pc_with_the_wide_rule_gets_the_narrow_one(tmp_path):
    (tmp_path / "sudoers.d").mkdir()
    (tmp_path / "sudoers.d/.tgos-ab12CD.new").write_text("")                                             # a power cut in the middle of an earlier start
    code, file, left = narrow(tmp_path, WIDE + "\n")
    assert (code, left) == (0, []) and file.read_text() == NARROW + "\n" and file.stat().st_mode & 0o7777 == 0o440
    assert (tmp_path / "asked").read_text() == f"-cqf 440\n{NARROW}\n"
    inode = file.stat().st_ino
    assert narrow(tmp_path)[0] == 0 and file.stat().st_ino == inode, "the second start has nothing to do"


@pytest.mark.parametrize("text", [None, "", WIDE + ", /usr/bin/reboot\n", WIDE + "\n%wheel ALL=(ALL) ALL\n", "# " + WIDE + "\n", NARROW + "\n", WIDE.replace("%wheel", "someone") + "\n"])
def test_what_somebody_has_written_there_stays(tmp_path, text):
    code, file, left = narrow(tmp_path, text)
    assert (code, left) == (0, []) and (file.read_text() == text if text is not None else not file.exists()) and not (tmp_path / "asked").exists()


def test_a_link_is_left_alone(tmp_path):
    (tmp_path / "sudoers.d").mkdir()
    (tmp_path / "elsewhere").write_text(WIDE + "\n")
    (tmp_path / "sudoers.d/efibootmgr-config").symlink_to(tmp_path / "elsewhere")
    code, file, left = narrow(tmp_path)
    assert (code, left) == (0, []) and file.is_symlink() and (tmp_path / "elsewhere").read_text() == WIDE + "\n"


def test_a_rule_that_sudo_would_not_take_never_gets_there(tmp_path):
    """One file with a fault in it, and older versions of `sudo` refuse everything."""
    code, file, left = narrow(tmp_path, WIDE + "\n", checks="exit 1")
    assert (code, left) == (1, []) and file.read_text() == WIDE + "\n"


def test_the_name_of_the_new_file_is_one_that_sudo_passes_over(tmp_path):
    """sudoers(5): files in the folder whose name has a dot in it are skipped."""
    code, _, _ = narrow(tmp_path, WIDE + "\n", checks=f'echo "${{2##*/}}" > {tmp_path}/name')
    assert code == 0 and "." in (tmp_path / "name").read_text()


def test_the_unit_runs_where_the_file_is_and_may_write_only_there():
    unit = UNIT.read_text().splitlines()
    for line in ("ConditionPathExists=/etc/sudoers.d/efibootmgr-config", "Type=oneshot", "ExecStart=/usr/libexec/tgos/tgos-boot-windows-rule", "ProtectSystem=strict", "ReadWritePaths=/etc/sudoers.d",
                 "ProtectHome=yes", "NoNewPrivileges=yes", "CapabilityBoundingSet=", "PrivateNetwork=yes", "TimeoutStartSec=20", "Before=systemd-user-sessions.service"):
        assert line in unit, line
    build = (REPO / "image/build/build.sh").read_text()
    assert 'python3 "$CTX/image/build/boot-windows.py"\n' in build and build.index("boot-windows.py") > build.index("mode=0755")
    assert "ln -sfn ../tgos-boot-windows-rule.service /usr/lib/systemd/system/multi-user.target.wants/tgos-boot-windows-rule.service\n" in build
    check = next(l for l in build.splitlines() if l.endswith("| visudo -cqf -"))
    given = subprocess.run(["bash", "-c", check.split(" | ")[0].replace("/usr/libexec/tgos/tgos-boot-windows-rule", str(PROGRAM))], capture_output=True, text=True).stdout
    assert given == NARROW + "\n"


ALLOWED = ("-n 0000", "-n 0003", "-n 001A", "-n FFFF")
REFUSED = ("", "-n", "-n 3", "-n 00031", "-n 000g", "-n 0003 -v", "-v -n 0003", "-n 0003 -B", "-B -b 0003", "-o 0003", "-n 0003\n-B", "-b 0003 -A", "-c -l x", "-N", "-O", "-t 0", "-n  0003", "--bootnext 0003")


def test_the_pattern_takes_the_one_command():
    pattern = NARROW.split("efibootmgr ")[1]
    assert all(re.search(pattern, a) for a in ALLOWED) and not any(re.search(pattern.replace("$", r"\Z"), a) for a in REFUSED)


def test_sudo_itself_takes_the_one_command(tmp_path):
    """`sudo -l COMMAND` ends with 0 only where the rules allow the command. The rules of the test take the place of /etc/sudoers in a mount namespace of their own."""
    if os.geteuid() != 0 or not VISUDO or not shutil.which("sudo") or subprocess.run(["unshare", "-m", "true"], capture_output=True).returncode:
        pytest.skip("needs root")
    (tmp_path / "sudoers").write_text(NARROW.replace("%wheel", "nobody").replace("/usr/sbin/efibootmgr", "/usr/bin/true") + "\n")
    (tmp_path / "sudoers").chmod(0o440)
    ask = 'mount --bind "$1" /etc/sudoers || exit 9; shift; while (($#)); do sudo -n -l -U nobody /usr/bin/true $1 >/dev/null 2>&1; echo $?; shift; done'
    said = subprocess.run(["unshare", "-m", "bash", "-c", ask, "x", tmp_path / "sudoers", *ALLOWED, *(r for r in REFUSED if "\n" not in r and "  " not in r)], capture_output=True, text=True).stdout.split()
    assert said[:len(ALLOWED)] == ["0"] * len(ALLOWED) and len(said) == len(ALLOWED) + len(REFUSED) - 2 and set(said[len(ALLOWED):]) == {"1"}, said
