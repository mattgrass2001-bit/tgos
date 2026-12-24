"""tools/personal-data.py: every kind of personal data that a log of a real PC holds is found in plain text (RL-04), and nothing of the kind stands in this repository's files.

Every value here is made up. Those that look real are cut in two, so that the last test does not find them in this file.
"""
import importlib.util
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools/personal-data.py"
spec = importlib.util.spec_from_file_location("personal_data", TOOL)
pd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pd)

# KIND | LINE, with < and > around what has to be found. A ^ is left out: it only keeps the last test from finding the value in this file.
# With a star: the 23 kinds of line of round 12. The old command found the three with two stars.
LINES = r"""
home folder | cp: cannot stat '/home/<js^mith>/x' | **
home folder | /var/home/<js^mith> | *
home folder | C:\Users\<Ja^ne> Doe\AppData | *
home folder | "path": "D:\\Users\\<js^mith>\\x"
home folder | /run/media/<js^mith>/USB
e-mail address | Author: <j.smith^@gmail.com> | *
e-mail address | Author: <j.smith^@posteo.de> | *
e-mail address | To: <J.Smith^@bluewin.ch>
MAC address | link/ether <a4:b^b:6d:1f:3e:77> brd ff:ff:ff:ff:ff:ff | **
MAC address | Address: <A4:B^B:6D:1F:3E:77> | *
MAC address | Physical Address. . : <A4-B^B-6D-1F-3E-77> | *
MAC address | /org/bluez/hci0/dev_<A4_B^B_6D_1F_3E_77>
MAC address | <enxa^4bb6d1f3e77>: flags=4163
disk id | /dev/disk/by-id/<ata-^WDC_WD40EZRZ-00GXCB0_WD-WCC7K0AAAAAA-part1> | **
disk id | <wwn-^0x50014ee2b0c1d2e3> -> ../../sda | *
disk id | <nvme-^Samsung_SSD_990_PRO_2TB_S7KHNJ0X000001> | *
disk id | <nvme-^eui.0025384431b0a1c2> | *
disk id | <scsi-^35000c500a1b2c3d4> | *
disk id | <usb-SanDisk_Ultra_4C530001230101-0^:0> | *
certificate | -----BEGIN CERTIFICATE-----\n<MIIC^UTCCAfagAwIBAgIUb0Zv> | *
private key or PGP block | -----BEGIN <EN^CRYPTED PRIVATE KEY>-----\nMIIEvQIBADANBgkq
private key or PGP block | -----BEGIN <PG^P MESSAGE>-----\nhQEMA1
serial number | 	Serial Number: <PF3A^BCDE> | *
serial number | usb 1-4: SerialNumber: <0F2A^77B1>
serial number | ID_SERIAL_SHORT=<S7KH^NJ0X000001>
serial number | ATTRS{serial}=="<5CD1^23ABCD>"
serial number | "serial": "<MXQ7^1200AB>"
serial number |   iSe^rial                 3 <0A1B^2C3D4E5F>
serial number | S/N: <2109^87654321>
UUID of a mainboard | 	UUID: <4c4c^4544-0051-3010-8052-b4c04f4d3832> | *
UUID of a mainboard | /sys/class/dmi/id/product_uuid:<4c4c^4544-0051-3010-8052-b4c04f4d3832>
machine-id | Machine ID: <3f1c^9a7be1d24d0f8a5b6c7d8e9f0a1b> | *
machine-id | $ cat /etc/machine-id\n<3f1c^9a7be1d24d0f8a5b6c7d8e9f0a1b>
machine-id | System Journal (/var/log/journal/<3f1c^9a7be1d24d0f8a5b6c7d8e9f0a1b>) is 8M
Wi-Fi network | 	SS^ID: <SmithFamily> | *
Wi-Fi network | wlan0  ESS^ID:"<Smith Family 5G>"
Wi-Fi network | device (wlp5s0): Activation: (wi^fi) connection '<Smith & Co>' has security
Steam account | <user^data/84321077>/config
Steam account | SteamID <7656^1198044586805> | *
Steam account | <[U:1^:84321077]>
public IP address | inet <84.^143.22.17>/24 | *
public IP address | Accepted publickey from <62.^12.22.17> port 22
public IP address | <200^3:e7:bf1a:2200:1c2d:3e4f:5a6b:7c8d> | *
public IP address | inet6 <2a0^2:810b:4340::1>/64
public IP address | inet6 <fe8^0::a6bb:6dff:fe1f:3e77>/64
name of a PC |  Static hostname: <sm^ith-tower> | *
name of a PC | _HOSTNAME=<sm^ith-tower>
name of a PC | Dec 24 20:11:07 <sm^ith-tower> kernel: Linux version
name of a PC | 2026-12-24T20:11:07+01:00 <sm^ith-tower> systemd[1]: Started
name of a PC | Linux <sm^ith-tower> 7.3.9-ogc1.1.fc45.x86_64 #1 SMP
name of a PC | \\<DE^SKTOP-4F2K9QX>\share
account in a prompt | [<jsmi^th@tower> ~]$ sudo dmesg
BitLocker recovery key | <1234^56-654321-123456-654321-123456-654321-123456-654321>
"""
LINES = [(kind, re.sub("[<>]", "", line), re.search("<(.*?)>", line, re.S)[1]) for kind, line in
         (x.replace("^", "").replace("\\t", "\t").replace("\\n", "\n").split(" | ")[:2] for x in LINES.strip().split("\n"))]
HARMLESS = """user@1000.service: Main process exited    getty@tty1.service    aes256-gcm@openssh.com,chacha20-poly1305@openssh.com    git@github.com:x/y
52:54:00:12:34:56 ff:ff:ff:ff:ff:ff 00:00:00:00:00:00    15:21:57-15:22:55    /home/user/x /var/home/$USER /home/<name> /home/linuxbrew/.linuxbrew
Serial Number: Not Specified    Serial Number: Default string    serial: 0123456789    ttyS0 serial console    Serial Number: 3300000019a1c4a4bd3c8b9f6d000000000019a1c4a4
usb 1-4: New USB device strings: Mfr=1, Product=2, SerialNumber=3    nvme-rdma.ko nvme-cli-2.15    ata-1: SATA max UDMA/133
inet 192.168.178.20 10.0.2.2 127.0.0.1 172.17.0.1 100.64.0.1 203.0.113.9    {}.3.9.1    {}.92.0.5    2.5.29.37    fe80::5054:ff:fe12:3456 2001:db8::1 fd00::1
Selected source 173.71.69.149 (2.fedora.pool.ntp.org)    aa:bb::cc    std::string    12:34:56    hostname=localhost    Dec 24 20:11:07 tgos kernel: x
root=UUID=4c4c4544-0051-3010-8052-000000000000    [root@tgos ~]# x    [user@bazzite ~]$ y    @pytest.mark.parametrize    noreply@anthropic.com
123456-123456    7656119    SSID=""    -----BEGIN CERTIFICATE-----""".replace("{}", "7")


def test_all_lines_of_the_round_are_here():
    assert len(LINES) == 53


@pytest.mark.parametrize("kind, line, text", LINES, ids=[f"{n}-{k}" for n, (k, _, _) in enumerate(LINES)])
def test_each_kind_is_found(kind, line, text):
    """RL-04: the command of rule 4 found 3 of the 23 lines of round 12, and the rules for archives 12."""
    for data in (f"first\n{line}\nlast\n".encode(), f"first\r\n{line}\r\nlast".encode(), f"first\n{line}".encode()):
        found = pd.look(data, {})
        assert (2 + ("machine-id\n" in line or "CERTIFICATE-----\n" in line), kind, text) in found


def test_what_only_looks_like_it_is_not_found():
    for line in HARMLESS.split("\n"):
        for part in line.split("    "):
            assert pd.look(part.encode(), {}) == [], part


def test_a_known_value_counts_only_where_it_is_known():
    known = {("home folder", "anna"): ("tests/", "docs/x.md"), ("serial number", "DOCK3"): ("",)}
    line = b"/home/" + b"anna/ serial: DOCK3"
    assert pd.look(line, known, "tests/a.py") == pd.look(line, known, "bench/tests/a.py") == pd.look(line, known, "docs/x.md") == []
    assert pd.look(line, known, "evidence/a.txt") == pd.look(line, known) == [(1, "home folder", "anna")]


def git(folder, *words):
    env = os.environ | {"GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null", "GIT_AUTHOR_DATE": "2026-12-24T00:00:00Z", "GIT_COMMITTER_DATE": "2026-12-24T00:00:00Z"}
    return subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=someone@" + "posteo.de", *words], cwd=folder, env=env, capture_output=True, check=True).stdout


def ask(folder, *words, stdin=b""):
    p = subprocess.run([sys.executable, "-I", TOOL, *words], cwd=folder, input=stdin, capture_output=True)
    return p.returncode, p.stdout.decode(), p.stderr.decode()


SERIAL = "Serial Number: PF3" + "ABCDE"


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, "init", "-qb", "dev")
    (tmp_path / "a.txt").write_text("one\ntwo\nthree\n" + SERIAL + "0\nfive\n")                     # was there before
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-qm", "first")
    git(tmp_path, "checkout", "-qb", "work")
    return tmp_path


def test_a_diff_is_read_for_what_it_adds(repo):
    (repo / "a.txt").write_text("zero\none\n+++ b/x\nthree\n" + SERIAL + "\nfive\nsix\n")             # one number changed
    (repo / "log 1.txt").write_text("ok\nmachine-id\n3f1c9a7be1d24d0f" + "8a5b6c7d8e9f0a1b\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "A log of /home/" + "jsmith")
    right = ["the message of a commit: home folder: jsmith", "a.txt, line 5: serial number: PF3" + "ABCDE", "log 1.txt, line 3: machine-id: 3f1c9a7be1d24d0f" + "8a5b6c7d8e9f0a1b"]
    for diff in (git(repo, "log", "-p", "dev.."), git(repo, "log", "-p", "-U0", "dev.."), git(repo, "-c", "color.ui=always", "log", "-p", "dev..")):
        code, said, _ = ask(repo, "diff", stdin=diff)
        assert code == 1 and sorted(said.splitlines()[:-1]) == sorted(right), said
    code, said, _ = ask(repo, "diff", stdin=git(repo, "diff", "dev...", "--", "a.txt"))
    assert code == 1 and said.splitlines()[:-1] == [right[1]]
    # what one commit adds and the next takes out again is public with the branch, and no diff against dev shows it
    (repo / "log 1.txt").unlink()
    (repo / "a.txt").write_text("one\n")
    git(repo, "commit", "-qam", "Without it")
    assert ask(repo, "diff", stdin=git(repo, "diff", "dev..."))[0] == 0 and right[1] in ask(repo, "diff", stdin=git(repo, "log", "-p", "dev.."))[1]


def test_a_diff_names_new_files_binary_ones_and_pictures(repo):
    (repo / ("jsmith" + "@posteo.de.txt")).write_text("x\n")
    (repo / "windows.reg").write_bytes(b"\xff\xfe" + SERIAL.encode("utf-16-le"))
    (repo / "screen.png").write_bytes(b"\x89PNG\r\n\x1a\n\0" + SERIAL.encode())
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "x")
    diff = git(repo, "log", "-p", "dev..")
    code, said, _ = ask(repo, "diff", stdin=diff)
    assert code == 1 and "the name of a file: e-mail address: jsmith" + "@posteo.de" in said and "windows.reg, in UTF-16: serial number: PF3" + "ABCDE" in said and "screen.png, " not in said
    assert "Look at the pictures yourself: screen.png\n" in said
    (repo / "elsewhere").mkdir()
    code, said, _ = ask(repo / "elsewhere", "diff", stdin=diff)
    assert code == 1 and "windows.reg: not read (a binary file" in said


def test_a_conflict_that_was_solved_by_hand_is_read(repo):
    for branch, text in (("work", "one\nmine\n"), ("dev", "one\ntheirs\n")):
        git(repo, "checkout", "-q", branch)
        (repo / "a.txt").write_text(text)
        git(repo, "commit", "-qam", branch)
    subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@example.org", "merge", "-q", "work"], cwd=repo, capture_output=True)
    (repo / "a.txt").write_text("one\nmine\ntheirs\n" + SERIAL + "\n")
    git(repo, "commit", "-qam", "both")
    code, said, _ = ask(repo, "diff", stdin=git(repo, "log", "-p", "--cc", "-1"))
    assert code == 1 and "a.txt, line 4: serial number: PF3" + "ABCDE" in said


def test_nothing_to_read_is_no_clean_answer(repo):
    for stdin in (b"", b"fatal: bad revision\n"):
        code, _, wrong = ask(repo, "diff", stdin=stdin)
        assert code == 2 and "Nothing came in to read" in wrong
    assert ask(repo)[0] == ask(repo, "files")[0] == ask(repo, "files", "not-there")[0] == ask(repo, "diff", "x")[0] == 2


def test_files_are_read_and_what_git_leaves_out_is_not(repo):
    (repo / ".gitignore").write_text("secret\n")
    for name in ("secret", "new.txt"):
        (repo / name).write_text(SERIAL + "\n")
    (repo / "link").symlink_to("/home/" + "jsmith/x")
    code, said, _ = ask(repo, "files", ".")
    assert code == 1 and "new.txt, line 1: serial number" in said and "secret" not in said and "link: home folder: jsmith" in said and said.endswith("3 places in 4 files\n"), said
    assert ask(repo, "files", "secret")[0] == 1 and ask(repo, "files", ".gitignore")[0] == 0


def test_rule_4_names_the_command():
    """The command there was a search of its own, which nobody tried on made-up lines."""
    text = (ROOT / "CONTRIBUTING.md").read_text()
    assert "`git log -p origin/dev.. | python3 -I tools/personal-data.py diff`" in text and "grep -nE" not in text


def test_every_known_value_is_still_in_use_or_named_with_a_place():
    for (kind, text), places in pd.known().items():
        assert kind in [k for k, _, _ in pd.KINDS], kind
        assert pd.look({"home folder": "/home/{}", "name of a PC": "hostname={}", "serial number": "serial: {}", "Wi-Fi network": "ss" + "id={}", "certificate": "-----begin " + "certificate-----\n{}",
                        "public IP address": "inet {}"}.get(kind, "{}").format(text).encode(), {}) != [], f"{kind}: {text} would not be found, so its line does nothing"


def test_no_file_of_this_repository_has_personal_data():
    """Text files, and the text in binary files. tests/test_archive_privacy.py reads the archives. The machine-ids are left out: one of a lab VM looks like the one of a PC, and there are 160."""
    found = []
    for name in pd.below(ROOT, []):
        path = ROOT / name
        if path.is_file() and not path.is_symlink() and not pd.archives.kind_of_file(path):
            found += [where.split(": ")[0] + ": " + where.split(": ")[1] for where in pd.in_file(path, name, HARMLESS_HERE)[0] if ": machine-id: " not in where]
    assert not found, ("\n".join(found[:30]) + "\nSee what it is: python3 -I tools/personal-data.py files FILE. Take it out if it belongs to a person or a real PC. Only when it is made up, public or from a "
                       "lab VM, add it to tools/personal-data-known.txt.")


HARMLESS_HERE = pd.known()
