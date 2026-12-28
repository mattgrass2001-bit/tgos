"""tools/personal-data.py: every kind of personal data that a log of a real PC holds is found in plain text, and nothing of the kind stands in this repository's files.

Every value here is made up. Those that look real are cut in two, so that the last test does not find them in this file.
"""
import base64
import functools
import importlib.util
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools/personal-data.py"
spec = importlib.util.spec_from_file_location("personal_data", TOOL)
pd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pd)

# KIND | LINE, with < and > around what has to be found (‹ and › are a < and a > of the line). A ^ is left out: it only keeps the last test from finding the value in this file.
# With a star: one line of each of the 23 kinds that we tried first. The command that rule 4 named before finds the seven with two stars, and the rules for archives 15 of the 23.
LINES = r"""
home folder | cp: cannot stat '/home/<js^mith>/x' | **
home folder | /var/home/<js^mith> | **
home folder | C:\Users\<Ja^ne> Doe\AppData | *
home folder | "path": "D:\\Users\\<js^mith>\\x"
home folder | /run/media/<js^mith>/USB
home folder | trace:module:load_dll looking for L"Z:\\home\\<js^mith>\\.local\\x.dll"
home folder | \??\Z:\home\<js^mith>\x
account name | uid=1000(<js^mith>) gid=100(users) groups=100(users),10(wheel)
account name |            UID: 1000 (<js^mith>)
account name | pam_unix(sudo:session): session opened for user root(uid=0) by <js^mith>(uid=1000)
account name | sudo[4711]:   <js^mith> : TTY=pts/0 ; PWD=/x ; USER=root ; COMMAND=/usr/bin/true
account name | systemd-logind[1]: New session 2 of user <js^mith>.
account name | systemd-logind[1]: New session '2' of user '<js^mith>' with class 'user'
account name | sshd[1]: Accepted publickey for <js^mith> from 192.168.1.2 port 22
account name | USER=<js^mith>
account name | audit[1889]: USER_ACCT pid=1889 uid=1000 msg='op=PAM:accounting grantors=pam_unix ac^ct="<js^mith>" exe="/usr/bin/sudo"
account name | systemd[2001]: pam_unix(systemd-user:session): session opened for us^er <js^mith> by (uid=0)
account name | sddm-helper[1999]: pam_unix(sddm:session): session closed for us^er <js^mith>
account name | sshd[1]: Failed password for invalid us^er <js^mith> from 192.168.1.2 port 22 ssh2
account name | sshd[1]: Disconnected from us^er <js^mith> 192.168.1.2 port 22
account name | "Account^Name"\t\t"<js^mith77>"
account name | Registered Owner:          <js^mith>
account in a prompt | [<jsmi^th@tower> ~]$ sudo dmesg
account in a prompt | <jsmi^th@tower>:~/src/tgos$ ls
account in a prompt |    [<jsmi^th@tower> ~]$ ls
account in a prompt | › [<jsmi^th@tower> ~]$ ls
account in a prompt | (venv) <jsmi^th@tower>:~$ ls
account in a prompt | ⬢[<jsmi^th@toolbx> ~]$ ls
e-mail address | Author: <j.smith^@gmail.com> | **
e-mail address | Author: <j.smith^@posteo.de> | *
e-mail address | To: <J.Smith^@bluewin.ch>
MAC address | link/ether <a4:b^b:6d:1f:3e:77> brd ff:ff:ff:ff:ff:ff | **
MAC address | Address: <A4:B^B:6D:1F:3E:77> | *
MAC address | Physical Address. . : <A4-B^B-6D-1F-3E-77> | *
MAC address | /org/bluez/hci0/dev_<A4_B^B_6D_1F_3E_77>
MAC address | <enxa^4bb6d1f3e77>: flags=4163
MAC address | mac:<a4:b^b:6d:1f:3e:77>
MAC address | BSSID:<a4:b^b:6d:1f:3e:77>
MAC address | <a4:b^b:6d:1f:3e:77>:Coffee
MAC address | dhcp_client_identifier = 01:<a4:b^b:6d:1f:3e:77>
MAC address | DHCPv6 Client DUID. . . : 00-01-00-01-2D-3E-4F-5A-<A4-B^B-6D-1F-3E-77>
MAC address | <A4\:B^B\:6D\:1F\:3E\:77>:44:WPA2
MAC address | IN=wlp5s0 OUT= MAC=ff:ff:ff:ff:ff:ff:<a4:b^b:6d:1f:3e:77>:08:00 SRC=192.168.1.1
MAC address | Boot0002* UEFI PXE PciRoot(0x0)/Pci(0x1c,0x0)/MAC(<a4bb^6d1f3e77>,0)
disk id | /dev/disk/by-id/<ata-^WDC_WD40EZRZ-00GXCB0_WD-WCC7K0AAAAAA-part1> | **
disk id | <wwn-^0x5^0014ee2b0c1d2e3> -› ../../sda | **
disk id | <nvme-^Samsung_SSD_990_PRO_2TB_S7KHNJ0X000001> | *
disk id | <nvme-^eui.^0025384431b0a1c2> | *
disk id | <scsi-^35000c500a1b2c3d4> | *
disk id | <usb-SanDisk_Ultra_4C530001230101-0^:0> | *
disk id | <mmc-^SD32G_0x1a2b3c4d>
disk id | LU WWN Device Id: <5 00^2538 e40a1b2d4>
disk id | E: ID_WWN=<0x5^002538e40a1b2d4>
disk id | wwn: <eui.^0025384431b0a1c2>
disk id | eui64     : <0025^384431b0a1c2>
disk id | subnqn    : <nqn.^1994-11.com.samsung:nvme:980PRO:M.2:S7KHNJ0X000001K>
disk id | Boot0004* UEFI PciRoot(0x0)/Pci(0x1,0x1)/NVMe(0x1,<A4-B^B-6D-F^F-FF-1F-3E-77>)
disk id | Namespace 1 IEEE EUI^-64:            <0025^38 4431b0a1c2>
disk id | ID_WWN=<nvme.^144d-53374b484e4a30583030303030314b-53616d73756e67-00000001>
disk id | Disk identifier: <4C4C^4544-0051-3010-8052-B4C04F4D3832>
certificate | -----BEGIN CERTIFICATE-----\n<MIIC^UTCCAfagAwIBAgIUb0Zv> | **
certificate | "pem": "-----BEGIN CERTI^FICATE-----\^r\^n<MIIC^UTCCAfagAwIBAgIUb0Zv>\^r\^nAbCd"
certificate | "ek_certificate": "<MIIC^UTCCAfagAwIBAgIUb0ZvAbCdEfGhIjKlMnOpQrStUvWx>", "ak_public": ""
certificate | ek_cert: <3082^0251308201f6a00302010202146f466fa1b2c3>
certificate | 00000000: <3082^ 0251 3082 01f6 a003 0201 0202 146f>  0..Q0.......0..o
certificate | 00000000  <30 82^ 02 51 30 82 01 f6  a0 03 02 01 02 02 14 6f>  |0..Q0..........o|
private key or PGP block | -----BEGIN <EN^CRYPTED PRIVATE KEY>-----\nMIIEvQIBADANBgkq
private key or PGP block | -----BEGIN <PG^P MESSAGE>-----\nhQEMA1
serial number | 	Serial Number: <PF3A^BCDE> | *
serial number | usb 1-4: SerialNumber: <0F2A^77B1>
serial number | ID_SERIAL_SHORT=<S7KH^NJ0X000001>
serial number | ATTRS{serial}=="<5CD1^23ABCD>"
serial number | "serial": "<MXQ7^1200AB>"
serial number |   iSe^rial                 3 <0A1B^2C3D4E5F>
serial number | S/N: <2109^87654321>
serial number | SerialNumber      : <PF3A^BCDE>
serial number | SerialNumber\n------------\n<PF3A^BCDE>
serial number | sn        : <S7KH^NJ0X000001K>
serial number | {"sn":"<S7KH^NJ0X000001K>"}
serial number | Serial Number: /<1ABC^234/CNWS20081234AB/>
serial number | Serial Number: ..<CN13^74034B00H1>.
serial number |   Serial ID: "<S6PU^NX0R777123>"
serial number | ID_SERIAL_SHORT=<20-1^234567>
serial number | Seriennummer: <PF3A^BCDE>
serial number | IdentifyingNumber : <PF3A^BCDE>
serial number | BiosSeralNumber                                         : <PF3A^BCDE>
serial number | Serial Number: `<PF3A^BCDE>`
serial number | - **Serial number:** <PF3A^BCDE>
serial number | | Serial number | <PF3A^BCDE> |
serial number | ID_SERIAL=<SanDisk_Ultra_USB_3.0_4C530^001230101-0>:0
serial number | [148 v1] Device Serial Number <a4-b^b-6d-f^f-ff-1f-3e-77>
serial number | /dev/nv^me0n1          /dev/ng0n1            <S7KH^NJ0X000001K>      Samsung SSD 990 PRO 2TB
serial number | /dev/input/by-id/<usb^-Logitech_G502_HERO_0A7B395F3437-event>-mouse
UUID of a mainboard | 	UUID: <4c4c^4544-0051-3010-8052-b4c04f4d3832> | *
UUID of a mainboard | /sys/class/dmi/id/product_uuid:<4c4c^4544-0051-3010-8052-b4c04f4d3832>
UUID of a mainboard | UUID : <4C4C^4544-0051-3010-8052-B4C04F4D3832>
machine-id | Machine ID: <3f1c^9a7be1d24d0f8a5b6c7d8e9f0a1b> | *
machine-id | $ cat /etc/machine-id\n<3f1c^9a7be1d24d0f8a5b6c7d8e9f0a1b>
machine-id | System Journal (/var/log/journal/<3f1c^9a7be1d24d0f8a5b6c7d8e9f0a1b>) is 8M
Wi-Fi network | 	SS^ID: <SmithFamily> | *
Wi-Fi network | wlan0  ESS^ID:"<Smith Family 5G>"
Wi-Fi network | device (wlp5s0): Activation: (wi^fi) connec^tion '<Smith & Co>' has security
Wi-Fi network | device (wlp5s0): Activation: starting connec^tion '<Smith Family 5G>' (9f1c9a7b-0000)
Wi-Fi network | Config: added 'ss^id' value '<Smith Family 5G>'
Wi-Fi network | 	ss^id <Smith Family 5G>
Wi-Fi network | /etc/NetworkManager/system-^connections/<Smith Family 5G>.nmconnection
Wi-Fi network | <Smith Family 5G>  9f1c9a7b-0000-4000-8000-0000000000^00  wifi      wlp5s0
Wi-Fi network | wlp5s0  wi^fi      connected     <Smith Family 5G>
Wi-Fi network | wlp5s0  wi^fi      verbunden     <Smith Family 5G>
Wi-Fi network | Activation: (wifi) Stage 2 of 5 (Device Configure) successful. Connected to wireless net^work "<Smith Family 5G>"
Wi-Fi network | wlp5s0: Trying to associate with SS^ID '<Smith Family 5G>'
Wi-Fi network |     SS^ID name              : "<Smith Family 5G>"
Steam account | <user^data/84321077>/config
Steam account | SteamID <7656^1198044586805> | *
Steam account | <[U:1^:84321077]>
public IP address | inet <84.^143.22.17>/24 | *
public IP address | Accepted password from <62.^12.22.17> port 22
public IP address | <200^3:e7:bf1a:2200:1c2d:3e4f:5a6b:7c8d> | *
public IP address | inet6 <2a0^2:810b:4340::1>/64
public IP address | inet6 <fe8^0::a6bb:6dff:fe1f:3e77>/64
public IP address | inet addr:<84.^143.22.17>  Bcast:10.0.0.255
public IP address | ::ffff:<84.^143.22.17> port 22
public IP address | ESTAB 0 0 192.168.1.20:51820 <84.^43.22.17>:443
public IP address | https://<24.^31.22.17>/x
name of a PC |  Static hostname: <sm^ith-tower> | *
name of a PC | _HOSTNAME=<sm^ith-tower>
name of a PC | Dec 24 20:11:07 <sm^ith-tower> kernel: Linux version
name of a PC | 2026-12-24T20:11:07+01:00 <sm^ith-tower> systemd[1]: Started
name of a PC | Linux <sm^ith-tower> 7.3.9-ogc1.1.fc45.x86_64 #1 SMP
name of a PC | \\<DE^SKTOP-4F2K9QX>\share
name of a PC | Dez 24 20:11:07 <sm^ith-tower> kernel: Linux version
name of a PC | Mär 24 20:11:07 <sm^ith-tower> systemd[1]: Started
name of a PC | déc. 24 20:11:07 <sm^ith-tower> systemd[1]: Started
name of a PC |     Dec 24 20:11:07 <sm^ith-tower> kernel: Linux version
name of a PC | Thu 2026-12-24 20:11:07 CET <sm^ith-tower> systemd[1]: Started
name of a PC | systemd[1]: Hostname set to ‹<sm^ith-tower>›.
name of a PC | systemd-resolved[1]: Using system hostname '<sm^ith-tower>'.
name of a PC |    Host Name . . . . . . . . . . . . : <sm^ith-tower>
name of a PC | CsDNSHostName                                           : <sm^ith-tower>
name of a PC | [    5.123456] <sm^ith-tower> systemd[1]: Started
name of a PC | [12345.123456] <sm^ith-tower> kernel: usb 1-1: new
name of a PC | 1798143067.123456 <sm^ith-tower> systemd[1]: x
name of a PC | {"log": "first\^nDec 24 20:11:07 <sm^ith-tower> kernel: x\^nlast"}
name of a PC | journal.txt:12:Dec 24 20:11:07 <sm^ith-tower> kernel: x
name of a PC | 12:Dec 24 20:11:07 <sm^ith_tower> kernel: x
name of a PC | \e[0mDec 24 20:11:07 <sm^ith-tower> kernel: x
name of a PC | hostname: `<sm^ith-tower>`
name of a PC | ● <sm^ith-tower>\n    State: running
BitLocker recovery key | <1234^56-654321-123456-654321-123456-654321-123456-654321>
"""


def read(line):
    """(what the tool gets, what it has to find, how many lines above that are part of it)"""
    line = line.replace("\\t", "\t").replace("\\n", "\n").replace("\\e", "\x1b").replace("^", "")
    before, text, after = re.fullmatch("(.*?)<(.*?)>(.*)", line, re.S).groups()
    return (before + text + after).replace("‹", "<").replace("›", ">"), text, before.count("\n")


LINES = [(kind, *read(line)) for kind, line in (re.fullmatch(r"(.*?) \| (.*?)(?: \| \*\*?)?", x).groups() for x in LINES.strip().split("\n"))]
HARMLESS = """user@1000.service: Main process exited    getty@tty1.service    aes256-gcm@openssh.com,chacha20-poly1305@openssh.com    git@github.com:x/y
52:54:00:12:34:56 ff:ff:ff:ff:ff:ff 00:00:00:00:00:00    15:21:57-15:22:55    /home/user/x /var/home/$USER /home/<name> /home/linuxbrew/.linuxbrew
Serial Number: Not Specified    Serial Number: Default string    serial: 0123456789    ttyS0 serial console    Serial Number: 3300000019a1c4a4bd3c8b9f6d000000000019a1c4a4
usb 1-4: New USB device strings: Mfr=1, Product=2, SerialNumber=3    nvme-rdma.ko nvme-cli-2.15    ata-1: SATA max UDMA/133
inet 192.168.178.20 10.0.2.2 127.0.0.1 172.17.0.1 100.64.0.1 203.0.113.9    {}.3.9.1    {}.92.0.5    2.5.29.37    fe80::5054:ff:fe12:3456 2001:db8::1 fd00::1
Selected source 173.71.69.149 (2.fedora.pool.ntp.org)    aa:bb::cc    std::string    12:34:56    hostname=localhost    Dec 24 20:11:07 tgos kernel: x
root=UUID=4c4c4544-0051-3010-8052-000000000000    [root@tgos ~]# x    [user@bazzite ~]$ y    @pytest.mark.parametrize    noreply@anthropic.com
123456-123456    7656119    SSID=""    -----BEGIN CERTIFICATE-----    git clone git@codeberg.org:x/y.git    grub2 1:2.12.4.16    kernel-7.3.9.200
uid=0(root) gid=0(root)    uid=1000(user)    session opened for user root(uid=0) by (uid=0)    New session c1 of user sddm.    Connection to host failed: test for the user from here
Serial Number: 12:34:56    connection 'Wired connection 1'    MAC(525400123456,0x1)    nguid : 00000000000000000000000000000000    Hostname set to <localhost>.    HOSTNAME:PORT
[    5.123456] usb 1-1: new high-speed USB device    [    5.123456] systemd[1]: Started x    [    0.000000] tgos kernel: x    [    5.123456] x86/cpu: a    [   12.123456] a b: c
acct="(unknown)" exe=x    acct="root"    session closed for user root    Invalid user input: 7    | Serial number | what it is |    | wlan0 wifi connected x
SHA1 Fingerprint=A4:BB:6D:1F:3E:77:A4:BB:6D:1F:3E:77:A4:BB:6D:1F:3E:77:A4:BB    usb-Logitech_USB_Receiver-if02-event-mouse""".replace("{}", "7")
PROGRAM = """def connect(hostname: str, port: int) -> None:    hostname = args.host    f(hostname=self.name, serial=serial1)    ssid = b"abc"    if ssid == other:    user=me, logname=name
if not hostname:\n    raise ValueError    serial = sha256(data).hexdigest()    serial = b64decode(x)    node = platform.uname().nodename    hostname = name    dump(uid=4242)    FULL.format(uid=4242)    r"hostname|machine_id"    Serial: bl.Grub2.Serial"""


def test_each_kind_has_a_line():
    assert {kind for kind, *_ in LINES} == {kind for kind, *_ in pd.KINDS} and len(LINES) > 115


@pytest.mark.parametrize("kind, line, text, above", LINES, ids=[f"{n}-{x[0]}" for n, x in enumerate(LINES)])
def test_each_kind_is_found(kind, line, text, above):
    for data in (f"first\n{line}\nlast\n".encode(), f"first\r\n{line}\r\nlast".encode(), f"first\n{line}".encode()):
        assert (2 + above, kind, text) in pd.look(data, {})


def test_what_only_looks_like_it_is_not_found():
    for line in HARMLESS.split("\n"):
        for part in line.split("    "):
            assert pd.look(part.encode(), {}) == [], part


def test_a_program_has_words_where_a_log_has_names():
    for part in re.split("    (?! )|\n(?! )", PROGRAM):
        assert pd.look(part.encode(), {}, "src/x.py") == pd.look(b"#!/usr/bin/python3 -I\n" + part.encode(), {}, "image/x") == [], part
    for part in ('host' + 'name = "smith-tower"', "    Static host" + "name: smith-tower", "# Serial Number: PF3" + "ABCDE"):         # a log that a test has in it
        assert len(pd.look(part.encode(), {}, "tests/x.py")) == 1, part


CERTIFICATE = bytes.fromhex("30820251" + "308201f6" + "a003020102" + "0202146f") + b"\x30\x0d%b" + bytes(560)


def test_a_certificate_is_found_as_a_file_of_its_own_and_the_ones_of_lab_vms_pass(tmp_path):
    for name, issuer, text in (("ek.der", b"Some maker", [f"ek.der, in DER: certificate: {base64.b64encode(CERTIFICATE)[:64].decode()}"]), ("vm.der", b"swtpm-localca", [])):
        (tmp_path / name).write_bytes(CERTIFICATE % issuer)
        found = pd.in_file(tmp_path / name, name, {})[0]
        assert [x[:50] for x in found] == [x[:50] for x in text]
        line = base64.b64encode(CERTIFICATE % issuer).decode()
        for data in (f'"ek_certificate": "{line}"', "-----BEGIN " + "CERTIFICATE-----\n" + line[:64] + "\n" + line[64:128] + "\n" + line[128:], '"-----BEGIN ' + 'CERTIFICATE-----\\r\\n' + line[:64] + "\\r\\n" + line[64:]):
            assert [kind for _, kind, _ in pd.look(data.encode(), {})] == ["certificate"] * len(text)


def test_a_long_line_takes_seconds():
    """The line of each address was copied and read whole, so 300 KB of addresses in one line took more than a minute, and 5 MB hours."""
    start = time.monotonic()
    assert pd.look(b"84.43.22.17 " * 25_000, {}) == []
    assert time.monotonic() - start < 20


def test_a_known_value_counts_only_where_it_is_known(tmp_path):
    known = {("home folder", "anna"): ("tests/", "docs/x.md"), ("serial number", "DOCK3"): ("",)}
    line = b"/home/" + b"anna/ serial: DOCK3"
    assert pd.look(line, known, "tests/a.py") == pd.look(line, known, "docs/x.md") == []
    for name in ("evidence/a.txt", "", "bench/tests/a.py", "evidence/fixes/real-pc/tests/a.txt"):                       # a folder counts from the root of the repository
        assert pd.look(line, known, name) == [(1, "home folder", "anna")]
    assert ask(tmp_path, "files", ROOT / "bench/tests")[0] == 0                                              # also when the search runs in another folder


def test_a_blank_too_many_does_not_make_a_name_harmless_everywhere(tmp_path):
    names = tmp_path / "known.txt"
    names.write_text("# x\n\nhome folder: anna\ttests/  lab/ \nserial number: DOCK3\n")
    assert pd.known(names) == {("home folder", "anna"): ("tests/", "lab/"), ("serial number", "DOCK3"): ("",)}
    for line in ("home folder: anna\t", "home folder: anna\t ", "anna"):
        names.write_text(line)
        with pytest.raises(ValueError, match="line 1"):
            pd.known(names)


def test_a_folder_can_hold_every_text_of_one_kind(tmp_path):
    """KDE's files that we take over whole name the people who wrote them."""
    names = tmp_path / "names.txt"
    names.write_text("e-mail address: *\ta/whole/\n")
    harmless = pd.known(names)
    assert pd.is_known(harmless, "e-mail address", "x@example.org", "a/whole/b.qml")
    assert not pd.is_known(harmless, "e-mail address", "x@example.org", "a/b.qml") and not pd.is_known(harmless, "home folder", "x", "a/whole/b.qml")
    names.write_text("e-mail address: *\n")
    with pytest.raises(ValueError, match="in a folder only"):
        pd.known(names)


def git(folder, *words):
    env = os.environ | {"GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null", "GIT_AUTHOR_DATE": "2026-12-24T00:00:00Z", "GIT_COMMITTER_DATE": "2026-12-24T00:00:00Z"}
    return subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@example.org", *words], cwd=folder, env=env, capture_output=True, check=True).stdout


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


def test_a_diff_names_new_files_binary_ones_and_pictures(repo, tmp_path_factory):
    (repo / ("jsmith" + "@posteo.de.txt")).write_text("x\n")
    (repo / ("empty-jsmith" + "@posteo.de.txt")).write_text("")
    (repo / "windows.reg").write_bytes(b"\xff\xfe" + SERIAL.encode("utf-16-le"))
    (repo / "screen.png").write_bytes(b"\x89PNG\r\n\x1a\n\0" + SERIAL.encode())
    git(repo, "add", "-A")
    before = git(repo, "diff", "--cached")
    git(repo, "commit", "-qm", "x")
    for diff in (git(repo, "log", "-p", "dev.."), before):
        code, said, _ = ask(repo, "diff", stdin=diff)
        assert code == 1 and "windows.reg, in UTF-16: serial number: PF3" + "ABCDE" in said and "screen.png, " not in said
        assert "the name of a file: e-mail address: jsmith" + "@posteo.de" in said and "the name of a file: e-mail address: empty-jsmith" + "@posteo.de" in said
        assert "Look at the pictures yourself: screen.png\n" in said and "Exif" not in said
    code, said, _ = ask(tmp_path_factory.mktemp("elsewhere"), "diff", stdin=diff)
    assert code == 1 and "windows.reg: not read (a binary file" in said


def test_films_and_photos_of_a_phone_are_named_too_and_the_data_of_a_camera(tmp_path):
    """A photo of a real PC's screen can hold the place where it was taken, and nobody sees that in the picture."""
    films = {"a.heic": b"\0\0\0\x18ftypheic", "b.mp4": b"\0\0\0\x20ftypisom", "c.webm": b"\x1aE\xdf\xa3", "d.pdf": b"%PDF-1.7", "e.tiff": b"II*\0"}
    for name, start in films.items():
        (tmp_path / name).write_bytes(start + bytes(20) + SERIAL.encode())
    code, said, _ = ask(tmp_path, "files", *films)
    assert code == 0 and said.endswith("Look at the pictures yourself: a.heic, b.mp4, c.webm, d.pdf, e.tiff\n")
    (tmp_path / "a.jpg").write_bytes(b"\xff\xd8\xff\xe1\0\x20Ex" + b"if\0\0MM\0*")
    assert ask(tmp_path, "files", "a.jpg")[:2] == (1, "a.jpg: data of a camera, which can be a place (Exif)\n1 places in 1 files\nLook at the pictures yourself: a.jpg\n")


def test_a_binary_file_that_a_later_commit_replaces_is_read(repo):
    """The folder has only the last version; the first one is public with the branch."""
    for text in (SERIAL, "nothing"):
        (repo / "windows.reg").write_bytes(b"\xff\xfe" + text.encode("utf-16-le"))
        git(repo, "add", "-A")
        git(repo, "commit", "-qm", "x")
    (repo / "below").mkdir()
    for words, folder in ((["log", "-p"], repo), (["log", "-p"], repo / "below"), (["log", "-p", "--binary"], repo), (["-c", "diff.noprefix=true", "log", "-p"], repo), (["-c", "diff.mnemonicPrefix=true", "log", "-p"], repo)):
        code, said, _ = ask(folder, "diff", stdin=git(repo, *words, "dev.."))
        assert code == 1 and said.splitlines()[0] == "windows.reg, in UTF-16: serial number: PF3" + "ABCDE", (words, said)
    assert ask(repo, "diff", stdin=git(repo, "log", "-p", "-1"))[0] == 0
    (repo / "windows.reg").write_bytes(b"\xff\xfe" + (SERIAL + "9").encode("utf-16-le"))                       # no commit has this one yet
    diff = git(repo, "diff")
    assert "windows.reg, in UTF-16: serial number" in ask(repo, "diff", stdin=diff)[1]
    (repo / "windows.reg").write_bytes(b"\0")
    assert "windows.reg: not read (a binary file" in ask(repo, "diff", stdin=diff)[1]


def test_the_address_of_an_author_is_read(repo):
    """It is public with each commit, and cannot be changed any more once it is on dev."""
    git(repo, "-c", "user.email=j.smith@" + "posteo.de", "commit", "-q", "--allow-empty", "-m", "x")
    for words in ([], ["--format=fuller"]):
        code, said, _ = ask(repo, "diff", stdin=git(repo, "log", "-p", *words, "dev.."))
        assert code == 1 and said.splitlines()[:-1] == ["the author of a commit: e-mail address: j.smith@" + "posteo.de"]
    git(repo, "commit", "-q", "--amend", "--allow-empty", "--reset-author", "-m", "x")
    assert ask(repo, "diff", stdin=git(repo, "log", "-p", "dev.."))[0] == 0
    # who picks or amends the commit of somebody else gives it an address of his own, which only `fuller` shows; it also wins over a format of the person's own
    git(repo, "-c", "user.email=j.smith@" + "posteo.de", "commit", "-q", "--amend", "--allow-empty", "--author", "T <t@example.org>", "-m", "x")
    diff = git(repo, "-c", "format.pretty=oneline", "log", "-p", "--format=fuller", "dev..")
    assert ask(repo, "diff", stdin=diff)[1].splitlines()[:-1] == ["the author of a commit: e-mail address: j.smith@" + "posteo.de"]


def test_a_diff_that_adds_nothing_personal_ends_with_0(repo):
    (repo / "Zuverlässig.bin").write_bytes(b"x\0y")
    (repo / "empty").write_text("")
    git(repo, "add", "-A")
    assert ask(repo, "diff", stdin=git(repo, "diff", "--cached")) == (0, "0 places in 2 added lines, names and lines of messages\n", "")
    git(repo, "commit", "-qm", "x")
    (repo / "Zuverlässig.bin").unlink()
    (repo / "a.txt").chmod(0o755)
    assert ask(repo, "diff", stdin=git(repo, "diff"))[0] == 0
    (repo / "a.txt").unlink()                                                                              # with a serial number in it, which goes away
    assert ask(repo, "diff", stdin=git(repo, "diff"))[0] == ask(repo, "diff", stdin=git(repo, "diff", "--", "a.txt"))[0] == 0


def test_a_conflict_that_was_solved_by_hand_is_read(repo):
    for branch, text in (("work", "one\nmine\n"), ("dev", "one\ntheirs\n")):
        git(repo, "checkout", "-q", branch)
        (repo / "a.txt").write_text(text)
        (repo / "b.reg").write_bytes(b"\0" + text.encode())
        git(repo, "add", "-A")
        git(repo, "commit", "-qm", branch)
    subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@example.org", "merge", "-q", "work"], cwd=repo, capture_output=True)
    (repo / "a.txt").write_text("one\nmine\ntheirs\n" + SERIAL + "\n")
    (repo / "b.reg").write_bytes(b"\xff\xfe" + SERIAL.encode("utf-16-le"))
    git(repo, "commit", "-qam", "both")
    code, said, _ = ask(repo, "diff", stdin=git(repo, "log", "-p", "--cc", "-1"))
    assert code == 1 and "a.txt, line 4: serial number: PF3" + "ABCDE" in said and "b.reg, in UTF-16: serial number: PF3" + "ABCDE" in said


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
    assert "`git log -p --format=fuller origin/dev.. | python3 -I tools/personal-data.py diff`" in text and "grep -nE" not in text


KNOWN = pd.known()


@functools.cache                                                                 # no fixture: pytest prints those when a test fails, and everybody can read the log of a run on GitHub
def everything():
    """(file, where in it, kind, text) of all that the search finds in this repository without its exceptions. Text files, and the text in binary files: tests/test_archive_privacy.py reads the archives."""
    found = []
    for name in pd.below(ROOT, []):
        path = ROOT / name
        if path.is_file() and not path.is_symlink() and not pd.archives.kind_of_file(path):
            found += [(name, *place[len(name):].split(": ", 2)) for place in pd.in_file(path, name, {})[0]]
    return found


def test_every_known_value_is_still_in_use():
    """A line that nothing needs any more hides a real name later on."""
    used = {(kind, known, place) for name, _, kind, text in everything() if name != "tools/personal-data-known.txt" for known in (text, "*") for place in KNOWN.get((kind, known), ())
            if name.startswith(place)}
    unused = [f"{kind}: {text}\t{place}" for (kind, text), places in KNOWN.items() for place in places if (kind, text, place) not in used]
    assert not unused, "\n".join(unused) + "\nNothing there needs these anymore: take the line, or its folder, out of tools/personal-data-known.txt."


def test_a_name_that_somebody_can_have_is_known_in_a_folder_only():
    assert not [text for (kind, text), places in KNOWN.items() if kind in ("home folder", "account name") and "" in places]


def test_no_file_of_this_repository_has_personal_data():
    """The machine-ids are left out: one of a lab VM looks like the one of a PC, and there are more than 100. The message names the place and not the text."""
    found = [f"{name}{where}: {kind}" for name, where, kind, text in everything() if kind != "machine-id" and not pd.is_known(KNOWN, kind, text, name)]
    assert not found, ("\n".join(found[:30]) + "\nSee what it is: python3 -I tools/personal-data.py files FILE. Take it out if it belongs to a person or a real PC. Only when it is made up, public, from a "
                       "lab VM or a word that is no name at all, add it to tools/personal-data-known.txt, with the file or its folder.")
