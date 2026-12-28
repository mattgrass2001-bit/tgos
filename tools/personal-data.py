"""Look for personal data in what is about to become public (CONTRIBUTING.md, rule 4).

usage: git log -p --format=fuller origin/dev.. | python3 -I tools/personal-data.py diff
                                                                              what these commits add, their messages, who wrote and who made them, and the names of files; also `git diff`
       python3 -I tools/personal-data.py files PATH...                        every file at or below the paths, in a git checkout those that git has or would add

It names each place, the kind and the text that it found, in ASCII and in UTF-16 text. It finds:
- a person's folder, an e-mail address, a Steam account, and the name of an account in a shell's prompt, in what `id` prints and in the journal's lines about logins and `sudo`;
- the name of a PC, a machine-id, the UUID of a mainboard, a serial number, a disk's id (WWN, EUI, NQN and the names in /dev/disk/by-id);
- a MAC address with colons, dashes or underscores, a public IPv4 or IPv6 address, the name of a Wi-Fi network;
- a certificate (PEM, DER, base64 or hex), a private key and a recovery key of BitLocker.

It does not find what has no form of its own, or one that much else has too:
- a person's name (tools/redact.py looks for the names it is given), and what stands in a picture, a film or a PDF: it names them, and those that hold data of a camera, which can be a place;
- what stands in base64 other than a certificate, such as the event log and the IMA log of `tgos attest`: on a real PC they name its disks, network cards and files;
- a serial number, the name of a network, a PC or an account, or a machine-id without the word for it, as in the tables of `lsblk`, `nmcli device wifi` and `ls -l`;
- a serial number of letters only or of 28 and more hex digits, a MAC address with dots or without separators, and an IPv4 address of numbers below 100 without a word such as `inet`, a port or a prefix;
- the UUID of a file system or a partition, and a TPM's keys;
- in the file of a program: a name that is one plain word without quotes, because `hostname: str` is no PC;
- the changes of a merge commit, unless `git log` gets `--cc`.
Archives are read as tools/archive_privacy.py reads them, which knows fewer kinds.

What is known to be harmless stands in tools/personal-data-known.txt: made-up values, public addresses of other projects, lab VMs. Add a line only for such a value.
Exit status: 0 nothing found, 1 something was found or not read, 2 a wrong call, or nothing came in to read.
"""
import base64
import hashlib
import importlib.util
import ipaddress
import os
import pathlib
import re
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent


def load(name: str):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    module = sys.modules[name] = importlib.util.module_from_spec(spec)          # dataclasses look the module up
    spec.loader.exec_module(module)
    return module


archives, chatlinks = load("archive_privacy"), load("chatlinks")
UUID = rb"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}"
HEX32 = rb"(?<![0-9a-f])([0-9a-f]{32}|" + UUID + rb")(?![0-9a-f])"
IS = rb"[\"'}\])`*]{0,3}[ \t.]{0,80}(?:==?|:|\|)[ \t`*]{0,80}"                  # `NAME: x`, `NAME=x`, `"NAME": "x"`, `ATTRS{NAME}=="x"`, Markdown; nvme, PowerShell and ipconfig fill up with blanks or dots
SERIAL = rb"(?:(?<![a-z])serial(?:[ _-]?(?:number|no\.?|nr\.?|short|id))?|seriennummer|identifyingnumber|biosseralnumber|(?<![a-z0-9])s/?n)"
SERIAL_VALUE = rb"([a-z0-9][a-z0-9._+/-]{4,80})(?![a-z0-9._+/(-])"
ACCOUNT = rb"([a-z_][a-z0-9_.-]{0,31})"
HOST = rb"([a-z0-9][a-z0-9._-]{0,63})"
START = rb"(?:^[^a-z0-9\n]{0,12}|\\n|^[^\s:]{0,200}:?[0-9]{1,7}:|\x1b\[[0-9;]{0,9}m)"      # of a line in a log; also as JSON, grep -n and a program with colors write it
NEWLINE = rb"(?:\\{1,2}[rn]|[\s\",]){1,20}"                                      # also as JSON or a program writes it
BYTE = rb"[ :]{0,2}[0-9a-f]{2}"

# Kind, words, pattern. A pattern is only tried on a line that has one of its words, and on the two lines below it: 150 MB of logs take seconds that way. All of it is looked for in the text in lower case.
# A word that is a pattern itself is looked for in the text's SHAPE, in which every digit and every letter from a to f is a 0. The last group that matched is what was found.
KINDS = [
    ("home folder", (b"home/", b"home\\", b"/users", b"\\users", b"run/media/"), rb"(?:/home/|/run/media/|/users/|(?:[a-z]:)?(?:\\{1,2}|/)users(?:\\{1,2}|/)|\\home\\{1,2})([a-z0-9_\x80-\xff][^\x00-\x20/\\\"'<>:;,|*?`()\[\]{}$]*)"),
    ("account name", (b"uid", b"gid="), rb"(?<![a-z0-9])[ug]id(?:=|:\s{1,20})[1-9][0-9]{3,9} ?\(" + ACCOUNT + rb"\)"),                     # `id`, coredumpctl
    ("account name", (b"(uid=", b"sudo"), rb"(?:(?<![a-z])(?:by|user) " + ACCOUNT + rb"\(uid=[0-9]|(?<![a-z])sudo(?:\[[0-9]{1,9}\])?:\s{1,16}" + ACCOUNT + rb" : )"),
    ("account name", (b"acct=", b"for user ", b"invalid user ", b"from user ", b"authenticating user ", b"accountname"),               # pam, audit, sshd, Steam
     rb"(?:(?<![a-z])acct=\"|session (?:opened|closed) for user |(?:invalid|from|authenticating) user (?=\S{1,40}(?: from)? [0-9a-f.:]{3,45} )|\"accountname\"\s{1,20}\")" + ACCOUNT + rb"(?![a-z0-9_(-])"),
    ("account name", (b" of user ", b"accepted ", b"failed ", b"unix-user:", b"user=", b"logname=", b"registered"), rb"(?:session '?[a-z0-9]{1,8}'? of user '?|(?:accepted|failed) [a-z/-]{1,30} for (?=\S{1,40} from )"
     rb"|unix-user:|(?<![a-z_-])(?:logname|r?user|sudo_user)=[\"']?|registered ?owner" + IS + rb")" + ACCOUNT + rb"(?![a-z0-9_(-])"),
    ("account in a prompt", (b"@",), rb"^(?:[^a-z0-9\n]{0,12}|\([a-z0-9_.-]{1,40}\) )([a-z_][a-z0-9_-]{0,31}@[a-z0-9.-]{1,64})(?: [^\]\n]{1,60}\]?|:[~/][^\n$#]{0,60})[$#%>](?:\s|$)"),
    ("e-mail address", (b"@",), rb"([a-z0-9._%+-]{1,64}@[a-z0-9-]{1,63}(?:\.[a-z0-9-]{1,63}){0,8}\.[a-z]{2,24})(?![a-z])"),
    ("Steam account", (b"765611", b"steam_", b"[u:1:", b"userdata/"), rb"(?<![0-9])(765611(?:9[89]|[0-9]{2}(?<!90)(?<!91)(?<!92)(?<!93)(?<!94)(?<!95)(?<!96))[0-9]{9}(?![0-9])|steam_[0-5]:[01]:[0-9]{3,}|\[u:1:[0-9]{3,}\]|userdata/[1-9][0-9]{4,11}(?![0-9]))"),
    # A longer row of bytes is a fingerprint, except for the id of a DHCP client, which is a number and the address, and in the line of a firewall, which has two addresses in one.
    ("MAC address", re.compile(rb"00:00:00:00:00:00|00-00-00-00-00-00|00_00_00_00_00_00|00\\{1,2}:00\\{1,2}:00\\"), rb"(?<![0-9a-f])(?<![^0-9a-z][0-9a-f]{2}[:_-])(?:01[:-]|00[:-]03[:-]00[:-]01[:-]|00[:-]01[:-]00[:-]01[:-](?:[0-9a-f]{2}[:-]){4})?"
     rb"([0-9a-f]{2}(\\{0,2}:|[_-])[0-9a-f]{2}(?:\2[0-9a-f]{2}){4})(?![0-9a-f])(?!\2[0-9a-f]{2}(?![0-9a-z]))"),
    ("MAC address", (b"enx", b"wlx", b"mac(", b"mac="), rb"(?<![a-z0-9])((?:en|wl)x[0-9a-f]{12}(?![0-9a-z])|(?<=mac\()[0-9a-f]{12}(?![0-9a-z])|(?:(?<=mac=)|(?<=mac=[0-9a-f:]{18}))[0-9a-f]{2}(?::[0-9a-f]{2}){5}(?=:))"),
    ("public IP address", re.compile(rb"\.0{1,3}\.0{1,3}\.0"), rb"(?<![0-9a-z._-])(?<![^a-z]:)((?:[0-9]{1,3}\.){3}[0-9]{1,3})(?![0-9a-z_-]|\.[0-9])"),
    ("public IP address", re.compile(rb"0000:[0:]{3}"), rb"(?<![0-9a-z:.])((?:[23][0-9a-f]{3}|fe80):(?=[0-9a-f:]*:)[0-9a-f:]{3,35})(?![0-9a-z:])"),
    ("Wi-Fi network", (b"ssid",), rb"(?<![a-z])e?ssid(?: name| [0-9]{1,3})?(?:" + IS + rb"| (?=[\"']))(?:\"([^\"\n]{1,32})\"|'([^'\n]{1,32})'|([^\s\"',;:()]{1,32})(?![^\s,;:)]))"),
    ("Wi-Fi network", (b"(wifi)", b"(wi-fi)", b"access point '", b"connection '", b"'ssid' value '"), rb"(?:\((?:wifi|wi-fi)\)[^\n']{0,60} |access point |connection |'ssid' value )'([^'\"\\\n]{1,64})'"),
    ("Wi-Fi network", (b"wireless network \"",), rb"wireless network \"([^\"\n]{1,64})\""),             # NetworkManager
    ("Wi-Fi network", (b"\tssid", b"general.connection", b" wifi ", b".nmconnection"), rb"(?:^(?:\t{1,2}ssid:? |general\.connection:\s{1,40}|\S{1,20}\s{2,20}wifi\s{2,20}[^\s|]{1,20}\s{2,20})(\S[^\n]{0,63}?)\s*$"
     rb"|^(\S[^\n]{0,63}?)\s{2,40}" + UUID + rb"\s{2,40}wifi\s|system-connections/([^\n/$(<{*]{1,64}?)\.nmconnection)"),                                              # iw, nmcli
    ("name of a PC", (b"hostname", b"host name", b"nodename", b"computername", b"computer name", b"csname"),
     rb"(?:(?:(?<![a-z])|dns)host ?name|nodename|(?:computer ?|(?<![a-z])cs)name)(?:" + IS + rb"[\"']?|(?: set)?(?: to)? [<'\"])" + HOST + rb"(?![a-z0-9({$%\\*.-])"),
    ("name of a PC", (b"desktop-", b"laptop-"), rb"(?<![a-z0-9-])((?:desktop|laptop)-(?=[a-z]*[0-9])[a-z0-9]{7})(?![a-z0-9-])"),
    # the journal's lines, `Dec 24 20:11:07 PC kernel: `, with the month in any language, and with its two longer forms of the time; then short-monotonic and short-unix, where dmesg has no PC
    ("name of a PC", (re.compile(rb"0 00:00:00[. ]"), re.compile(rb"0000-00-00(?:t00:| 00:00:00)")), START + rb"(?:[a-z\x80-\xff]{3,9}\.? [ 0-3][0-9] [0-9:]{8}(?:\.[0-9]+)?|20[0-9]{2}-[0-9]{2}-[0-9]{2}t[0-9:.,+-]{8,40}"
     rb"|[a-z\x80-\xff]{2,9}\.? 20[0-9]{2}-[0-9]{2}-[0-9]{2} [0-9:.]{8,15} [a-z0-9:+-]{2,6}) " + HOST + rb" [a-z0-9_.@()/-]{1,64}(?:\[[0-9]+\])?: "),
    ("name of a PC", re.compile(rb"0\.000000\]? "), START + rb"(?:\[\s{0,9}[0-9]{1,9}\.[0-9]{6}\]|[0-9]{10}\.[0-9]{6}) " + HOST + rb" (?:kernel|[a-z0-9_.@()/-]{1,64}\[[0-9]+\]): "),
    ("name of a PC", (b" smp ", b" #1 ", b"\xe2\x97\x8f "), rb"(?:^\s{0,8}linux ([a-z0-9.-]{1,64}) [0-9]+\.[0-9]+\.[0-9]+-|^\xe2\x97\x8f " + HOST + rb"\s*\n\s{1,8}state: )"),                # uname, systemctl
    ("machine-id", (b"machine-id", b"machine id", b"machine_id", b"machineid", b"/journal/", b"entries/"), rb"(?:machine[-_ ]?id[\"']?[^\n]{0,20}\n?[^\n0-9a-f]{0,10}|/journal/|entries/)" + HEX32),
    ("disk id", (b"ata-", b"scsi-", b"nvme-", b"mmc-", b"wwn-0x", b"usb-"),                                 # the names in /dev/disk/by-id
     rb"(?<![a-z0-9])(wwn-0x[0-9a-f]{8,32}|nvme-(?:eui|uuid|nvme)\.[0-9a-f-]{8,}|scsi-[0-9][0-9a-f]{16,}|(?:ata|nvme|scsi|mmc)-(?=[^\s\"']{0,99}[0-9])[a-z0-9][^\s\"'/_]{0,99}_[^\s\"'/,;)\]]{4,99}|usb-[^\s/\"']{4,128}-0:0)"),
    ("disk id", (b"0x5", b"eui", b"naa.", b"nqn.", b"nvme(0x", b"wwn", b"wwid", b"nguid", b"disk identifier", b"nvme."),              # smartctl, nvme, lsblk, udevadm, efibootmgr, fdisk
     rb"(?:(?<![a-z0-9-])(0x5[0-9a-f]{15}(?![0-9a-z])|(?:eui|naa)\.[0-9a-f]{16,32}|nvme\.[0-9a-f]{4}-[0-9a-f]{2,80}-[0-9a-f]{2,120}-[0-9a-f]{8}|nqn\.[12][0-9]{3}[.-][0-9]{2}\.[^\s\"',]{8,223})|nvme\(0x[0-9a-f]{1,8},([0-9a-f]{2}(?:-[0-9a-f]{2}){7})\)"
     rb"|(?:wwn|wwid|eui-?64|nguid)[a-z_ ]{0,20}" + IS + rb"[\"']?([0-9a-f]{16}(?:[0-9a-f]{16})?|[0-9a-f] [0-9a-f]{6} [0-9a-f]{9}|[0-9a-f]{6} [0-9a-f]{10})(?![0-9a-z])|disk identifier: (0x[0-9a-f]{8}|" + UUID + rb"))"),
    ("serial number", (b"serial", b"seriennummer", b"identifyingnumber", b"biosseralnumber", b"s/n", b"sn:", b"sn=", b"sn\"", b"sn ", b"sn\t"), SERIAL + IS + rb"[\"']?[./]{0,2}" + SERIAL_VALUE),
    ("serial number", (b"iserial", b"device serial", b"serialnumber"), rb"(?:iserial\s{1,40}[0-9]{1,3}\s|device serial number |^\s{0,4}serialnumber\s{1,80}(?:-+\s{1,80})?)" + SERIAL_VALUE),              # lsusb, lspci, PowerShell
    ("serial number", (b"usb-", b"/dev/nvme"), rb"(?:(?<![a-z0-9])(usb-[^\s/\"']{2,99}_(?=[a-z]*[0-9])[a-z0-9]{6,40}-(?:event|if|video|mouse|00))|^/dev/nvme[0-9]{1,3}n[0-9]{1,3}\s{1,20}(?:/dev/ng[0-9n]{3,8}\s{1,20})?(?=[a-z]*[0-9])([a-z0-9_-]{8,20})\s)"),
    ("UUID of a mainboard", (b"uuid",), rb"(?:(?<![a-z])(?:product|system|smbios|hardware|bios|dmi)[ _-]?uuid" + IS + rb"[\"']?|^\s{0,8}uuid\s{0,80}: )(" + UUID + rb")"),
    ("certificate", (b"begin certificate", b"begin trusted certificate"), rb"-----begin (?:trusted )?certificate-----" + NEWLINE + rb"([a-z0-9+/]{20,76})"),
    # How each certificate starts (two sequences, version 3, the serial number), in base64, as `tgos attest` writes a TPM's, and in hex. An event log has the makers' ones behind the number of an owner.
    ("certificate", (b"gawibagi",), rb"(mii[a-z0-9+/]{2}[dtjz]cc[a-z0-9+/]{3}gawibagi[a-z0-9+/]{0,45})"),
    ("certificate", (b"a003020102", b"a003 0201 02", b"a0 03 02 01 02", b"a0:03:02:01:02"), rb"(?<![0-9a-f])(30[ :]?82(?:" + BYTE + rb"){2}[ :]{0,2}30[ :]{0,2}82(?:" + BYTE + rb"){2}[ :]{0,2}a0(?:" + BYTE + rb"){5,20})"),
    ("private key or PGP block", (b"private key-", b"begin pgp "), rb"-----begin ((?:[a-z0-9]{1,16} ){0,3}private key|pgp [a-z ]{3,30})-----" + NEWLINE + rb"[a-z0-9+/=:]{5,}"),
    ("BitLocker recovery key", re.compile(rb"000000-000000-(?:000000-){5}000000"), rb"(?<![0-9-])((?:[0-9]{6}-){7}[0-9]{6})(?![0-9-])"),
]
KINDS = [(kind, words if isinstance(words, tuple) else (words,), re.compile(rx, re.M)) for kind, words, rx in KINDS]

ROLES = rb"(?:security|secalert|noreply|no-reply|postmaster|packager|releng|build|ftpmaster|infrastructure|git)"
OK = {   # what has the form but is not personal
    "home folder": re.compile(rb".|user|users|tgos|lab(?:home|[0-9-].*)?|player[0-9]*|public|default|all|shared|defaultapppool|linuxbrew|root|runner|deck|steamuser|name|username|account|group|folder|guest|system"),       # placeholders, accounts of the lab, folders of systems, GitHub's machines
    "account name": re.compile(rb".|user|root|nobody|tgos|lab(?:[0-9-].*)?|tester|player[0-9]*|liveuser|runner|deck|name|username|sddm|gdm.*|plasmalogin|greeter|geoclue|avahi|polkitd|on|off|auto|true|false|none"),       # ... and accounts of the system
    "account in a prompt": re.compile(rb"(?:root|user|liveuser|lab|tester)@(?:localhost.*|bazzite|fedora|tgos.*|lab.*|host)"),
    "e-mail address": re.compile(ROLES + rb"@.*|.*@(?:(?:[a-z0-9-]+\.)*example(?:\.[a-z]+)?|.*\.invalid|openssh\.com|users\.noreply\.github\.com|lists\..*|.*vger\.kernel\.org|github\.com)"
                                 rb"|.*@(?:[0-9]+|tty[a-z]*[0-9]*|pytest|functools)\..*|.*\.(?:service|socket|slice|mount|timer|target|device|path|scope|conf|rules|desktop)|[0-9a-f]{12}@.*|[0-9]{14}\.[0-9a-z.-]*@.*"),     # units, decorators, images, messages of mailing lists
    "MAC address": re.compile(rb"52.{1,3}54.{1,3}00.*|[04]2(?:.{1,3}00){5}|(..).{1,3}(?:\1.{1,3}){4}\1|(?:(?:en|wl)x)?525400.*|01.00.5e.*|33.33.*|0+"),          # QEMU's own, 00:00:... and ff:ff:..., the ones of a group
    "Wi-Fi network": re.compile(rb"wired connection [0-9]+|lab(?:-.*)?|en[ops][0-9a-z]*|lo|off/any|str|bytes|none|null|[^0-9a-z\x80-\xff]+"),
    "disk id": re.compile(rb".*qemu.*|nqn\..*\.discovery|[0-]+"),
    "serial number": re.compile(rb"[^0-9]*|(?:0x)?[0-9a-f]{28,}|0x[0-9a-f]{1,8}|[0-9]{1,2}(?:[.:][0-9]+)+|0*1?2345678?9?0?|0+|[^_]*[0-9]\.[0-9][^_]*|(..)(?:-\1)+"),    # words; a certificate's number; times and versions
    "UUID of a mainboard": re.compile(rb"([0-9a-f])\1{7}-.*"),
    "Steam account": re.compile(rb"76561197960265728"),                          # account 0, from which the numbers are counted
    "public IP address": re.compile(rb"2\.5\.(?:4|29)\..*|2\.23\.133\..*|1\.[0-3]\..*|8\.8\.(?:8\.8|4\.4)|9\.9\.9\.9"),        # numbers of kinds of objects (OID); name servers for everybody
    "machine-id": re.compile(rb"(.)\1*|(?:0123456789abcdef){2}"),
    "name of a PC": re.compile(rb"localhost.*|bazzite|fedora|tgos.*|lab(?:-.*)?|host|hostname|[0-9.]+|yes|no|on|off|none|null|true|false|unknown|set|port|str|bytes"),
}
IP_WORDS = re.compile(rb"(?<![a-z])(?:ip|ipv4|inet|addr|address|gateway|via|peer|remote|from|src|source|dst|host)(?![a-z])")
PROGRAMS = (".py", ".js", ".ts", ".c", ".h", ".rs", ".go")                       # a text stands in quotes there; `hostname: str` and `serial = args.serial` are no names
IN_A_PROGRAM = re.compile(rb"[a-z_]+[0-9]?(?:\.[a-z_]+[0-9]?)*\.?")
MAKERS = ("data/tpm-roots/", "data/wellknown-keys/", "evidence/fetched/", "tests/fixtures/secureboot-certs/")      # certificates of makers
PICTURE = re.compile(rb"\x89PNG\r\n|\xff\xd8\xff|GIF8|RIFF....WEBP|BM.{4}\0{4}|II\*\0|MM\0\*|....ftyp|\x1aE\xdf\xa3|%PDF-", re.S)          # also a phone's photos, films and PDF
CAMERA = re.compile(rb"Exif\0\0|eXIf")
SHAPE = bytes(48 if chr(c) in "0123456789abcdef" else c for c in range(256))


def is_public(text: bytes, before: bytes, after: bytes) -> bool:
    """`before` and `after`: what stands on the same line."""
    try:
        address = ipaddress.ip_address(text.decode())
    except ValueError:
        return False
    if address.version == 6:                                                    # fe80::...ff:fe... has a MAC address in it
        return address.is_global if text[:4] != b"fe80" else address.packed[11:13] == b"\xff\xfe" and address.packed[8:11] != b"\x50\x54\x00"
    if not address.is_global or address.is_multicast or b"pool.ntp.org" in after:          # a time server of the public pool
        return False
    sign = IP_WORDS.search(before) or IP_WORDS.search(after) or before.endswith((b"//", b":")) or re.match(rb":[0-9]|/[0-9]{1,2}(?![0-9.])", after)
    return max(address.packed) >= 100 or bool(sign)                             # else it is as a rule a version, a section of a standard or an OID


def is_of_a_vm(data: bytes, at: int) -> bool:
    """Has swtpm made the certificate that starts here in base64? Its name stands in none of a real TPM."""
    start = re.sub(rb"\\{1,2}[rn]|[^A-Za-z0-9+/]", b"", data[at:at + 400])
    return b"swtpm-localca" in base64.b64decode(start[:len(start) // 4 * 4])


def known(path: pathlib.Path = HERE / "personal-data-known.txt") -> dict[tuple[str, str], tuple[str, ...]]:
    """(kind, text) -> the folders or files where it is harmless, from the root of the repository; "" is everywhere. The text "*" is every text of that kind, and needs a folder."""
    out: dict = {}
    for number, line in enumerate(path.read_text().splitlines(), 1):
        if line and not line.startswith("#"):
            what, tab, where = line.partition("\t")
            kind, colon, text = what.partition(": ")
            if not colon or tab and not where.split():
                raise ValueError(f"{path.name}, line {number}: has to be `KIND: TEXT`, or that, a tab and at least one folder")
            if text == "*" and not where.split():
                raise ValueError(f"{path.name}, line {number}: every text of a kind can be harmless in a folder only")
            out[kind, text] = (*out.get((kind, text), ()), *(where.split() or [""]))
    return out


def is_known(harmless: dict, kind: str, text: str, name: str) -> bool:
    places = harmless.get((kind, text), ())
    return bool(places) and name.startswith((*places, "tools/personal-data-known.txt")) or name.startswith(harmless.get((kind, "*"), ()))


def lines_with(words: tuple, low: bytes, shape: bytes) -> list[tuple[int, int]]:
    """Where the lines are that have one of the words, each with the two lines below it: (start, end). No part of the text comes twice, because a line can have 5 MB."""
    parts, out = [], []
    for word in words:
        at = 0
        while True:
            if isinstance(word, bytes):
                at = low.find(word, at)
            else:
                at = m.end() if (m := word.search(shape, at)) else -1
            if at < 0:
                break
            end = first = low.find(b"\n", at)
            for _ in range(2):
                end = low.find(b"\n", end + 1) if end >= 0 else end
            parts.append((low.rfind(b"\n", 0, at) + 1, end if end >= 0 else len(low)))
            if first < 0:
                break
            at = first
    for start, end in sorted(parts):
        if out and start <= out[-1][1]:
            out[-1] = out[-1][0], max(end, out[-1][1])
        else:
            out.append((start, end))
    return out


def look(data: bytes, harmless: dict, name: str = "") -> list[tuple[int, str, str]]:
    """What stands in `data`, the text of the file `name`: (line, kind, text)."""
    found, data = {}, b"\n" + data
    low = data.lower()
    shape = low.translate(SHAPE)
    program = name.endswith(PROGRAMS) or data.startswith(b"\n#!") and b"python" in data[:60]
    for kind, words, rx in KINDS:
        for start, end in lines_with(words, low, shape):
            for m in rx.finditer(low, start, end):
                text, at = m[m.lastindex].rstrip(b"."), m.start(m.lastindex)
                if not text or kind in OK and OK[kind].fullmatch(text) or len(text) <= len(found.get((at, kind), "")):
                    continue
                if program and low[at - 4:at].rstrip(b" \t\r\n*")[-1:] in (b"=", b":", b"|") and IN_A_PROGRAM.fullmatch(text):
                    continue
                if kind == "public IP address" and not is_public(text, low[at - 80 if at > 80 else 0:at].rpartition(b"\n")[2], low[at + len(text):at + 160].partition(b"\n")[0]):
                    continue
                if kind == "certificate" and (name.startswith(MAKERS) or is_of_a_vm(data, at)):
                    continue
                found[at, kind] = data[at:at + len(text)]
    line, last, out = 0, 0, []
    for (at, kind), text in sorted(found.items()):
        line, last, shown = line + data.count(b"\n", last, at), at, text.decode("utf-8", "replace")
        if not is_known(harmless, kind, shown, name):
            out.append((line, kind, shown))
    return out


def in_content(path: pathlib.Path, name: str, harmless: dict) -> tuple[list[str], list[str]]:
    """What stands in the file at `path`, which is `name` in the repository, and what was not read."""
    data = path.read_bytes()
    if PICTURE.match(data):
        PICTURES.append(name)
        return [f"{name}: data of a camera, which can be a place (Exif)"] if CAMERA.search(data) else [], []
    if archives.kind_of_file(path):
        res = archives.scan_archive(path, archives.Rules(generic=True), name=name)
        return [f"{where}: {kind}" for where, kind in res.hits], [f"{where}: not read ({why})" for where, why in res.not_read]
    places = [f"{name}, line {line}: {kind}: {text}" for line, kind, text in look(data, harmless, name)]
    if data[:2] == b"\x30\x82":                                                  # a certificate as a file of its own
        places += [f"{name}, in DER: {kind}: {text}" for _, kind, text in look(base64.b64encode(data[:3000]), harmless, name) if kind == "certificate"]
    if b"\0" in data:
        places += [f"{name}, in UTF-16: {kind}: {text}" for _, kind, text in look(archives.utf16_text(data), harmless, name)]
    return places, []


def in_file(path: pathlib.Path, name: str, harmless: dict) -> tuple[list[str], list[str]]:
    """What stands in a file and in its name, and what was not read."""
    places = [f"{name}, in its name: {kind}: {text}" for _, kind, text in look(b"/" + os.fsencode(name), harmless, name)]
    try:
        if path.is_symlink():                                                    # git keeps where it points to
            return places + [f"{name}: {kind}: {text}" for _, kind, text in look(os.fsencode(os.readlink(path)), harmless, name)], []
        here, unread = in_content(path, name, harmless) if path.is_file() else ([], [])
    except OSError as e:
        return places, [f"{name}: not read ({e.strerror})"]
    return places + here, unread


PICTURES = []                                                                    # their names: a program sees no name in a picture
HUNK = re.compile(rb"(@@+) -\d+(?:,(\d+))? (?:-\S+ )*\+(\d+)(?:,(\d+))? @@+")
ESCAPES = {b"n": b"\n", b"t": b"\t", b"r": b"\r"}


def unquoted(name: bytes) -> bytes:
    """git writes a name with a letter outside ASCII, a quote or a backslash as "Zuverl\\303\\244ssig"."""
    return re.sub(rb"\\([0-7]{3}|.)", lambda m: bytes([int(m[1], 8)]) if len(m[1]) == 3 else ESCAPES.get(m[1], m[1]), name[1:-1]) if name[:1] == b'"' else name


def new_name(line: bytes) -> str:
    """The file that a line above a change names, such as `diff --git a/x b/x`, `diff --cc x` and `rename to x`."""
    what, _, rest = line.partition(b" ")
    word, _, rest = rest.partition(b" ")
    if word != b"--git":
        return os.fsdecode(unquoted(rest))
    old, new = unquoted(rest[:len(rest) // 2]), unquoted(rest[len(rest) // 2 + 1:])          # the same name twice; where it is not, `rename to` follows
    return os.fsdecode(new if old == new else new[2:])                           # diff.noprefix = true


def in_blob(number: str | None, name: str, harmless: dict) -> tuple[list[str], list[str]]:
    """What stands in a binary file, of which a diff has only the number. The folder may have a later one, so git's own copy is read. What is not committed yet only the folder has."""
    if number and number.isalnum():
        git, here = subprocess.run(["git", "-c", "safe.directory=*", "cat-file", "blob", number], capture_output=True), pathlib.Path(name)
        data = git.stdout if git.returncode == 0 else here.read_bytes() if here.is_file() else b""
        if git.returncode == 0 or hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest().startswith(number):
            with tempfile.NamedTemporaryFile() as f:
                f.write(data)
                f.flush()
                return in_content(pathlib.Path(f.name), name, harmless)
    return [], [f"{name}: not read (a binary file; run this in the folder of the repository, on the branch that has it)"]


def in_diff(data: bytes, harmless: dict) -> tuple[list[str], list[str], int]:
    """What the added lines, the names of files and the messages and authors of commits hold, what was not read, and how many lines were."""
    if re.search(rb"^\x1b\[[0-9;]*mdiff --git", data, re.M):                     # color.ui = always
        data = re.sub(rb"\x1b\[[0-9;]*m", b"", data)
    texts, unread, places, names, number, count, lines, i = {}, [], [], [""], None, 0, data.split(b"\n"), 0
    while i < len(lines):
        line = lines[i]
        i += 1
        if h := HUNK.match(line):
            parents, old, new, at = len(h[1]) - 1, int(h[2] or 1), int(h[4] or 1), int(h[3])
            while i < len(lines) and (old > 0 or new > 0 if parents == 1 else lines[i][:1] in (b" ", b"+", b"-", b"\\")):
                mark, text = lines[i][:parents], lines[i][parents:]
                i += 1
                if mark[:1] == b"\\":                                            # "\ No newline at end of file"
                    continue
                if b"-" not in mark:
                    if b"+" in mark:
                        texts.setdefault(names[-1], []).append((at, text))
                    new, at = new - 1, at + 1
                old -= b"+" not in mark
        elif line.startswith((b"diff --git ", b"diff --cc ", b"diff --combined ")):
            names.append(new_name(line))
            number, count = None, count + 1
        elif line.startswith((b"rename to ", b"copy to ")):
            names[-1] = new_name(line)
        elif line.startswith(b"deleted file mode "):
            names.pop()
        elif line.startswith(b"index "):                                         # index OLD..NEW MODE, or for a merge OLD,OLD..NEW
            number = os.fsdecode(line.split(b" ")[1].rpartition(b"..")[2])
        elif line.startswith((b"Binary files ", b"GIT binary patch")):
            if number is None or number.strip("0"):                              # else the file was taken away
                here, missed = in_blob(number, names[-1], harmless)
                places, unread = places + here, unread + missed
        elif line.startswith((b"    ", b"Author: ", b"Commit: ")):
            texts.setdefault("the message of a commit" if line[:1] == b" " else "the author of a commit", []).append((0, line.strip()))
    for name in dict.fromkeys(names[1:]):
        places += [f"the name of a file: {kind}: {text}" for _, kind, text in look(b"/" + os.fsencode(name), harmless, name)]
    for name, added in texts.items():                                            # together, because a key can stand below its name
        for line, kind, text in look(b"\n".join(t for _, t in added), harmless, name):
            at = added[line - 1][0]
            places.append(f"{name}{f', line {at}' if at else ''}: {kind}: {text}")
    return places, unread, count + sum(map(len, texts.values()))


def main(argv: list[str]) -> int:
    try:
        harmless = known()
    except ValueError as e:
        print(e, file=sys.stderr)
        return 2
    if argv[1:] == ["diff"]:
        places, unread, count = in_diff(sys.stdin.buffer.read(), harmless)
        read = f"{count} added lines, names and lines of messages"
    elif len(argv) > 2 and argv[1] == "files" and all(os.path.lexists(p) for p in argv[2:]):
        places, unread, count = [], [], 0
        for root in map(pathlib.Path, argv[2:]):
            files = [root] if root.is_symlink() or not root.is_dir() else [root / n for n in below(root, unread)]
            for path in files:
                here, missed = in_file(path, from_the_root(path), harmless)
                places, unread, count = places + here, unread + missed, count + 1
        read = f"{count} files"
    else:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    seen = list(dict.fromkeys(places))
    print(*unread, *seen, f"{len(seen)} places in {read}", sep="\n")
    if PICTURES:
        print(f"Look at the pictures yourself: {', '.join(PICTURES[:5])}{f' and {len(PICTURES) - 5} more' if len(PICTURES) > 5 else ''}")
    if not count and not unread:
        print("Nothing came in to read: is there a commit, and is this a diff?", file=sys.stderr)
        return 2
    return 1 if seen or unread else 0


def from_the_root(path: pathlib.Path) -> str:
    """The name that personal-data-known.txt has for a file of this repository, from whichever folder this runs."""
    full = os.path.abspath(path)
    return os.path.relpath(full, HERE.parent) if full.startswith(f"{HERE.parent}{os.sep}") else str(path)


def below(root: pathlib.Path, unread: list[str]) -> list[str]:
    """The files that git has or would add, also when `root` is a folder inside a checkout; else all."""
    git = subprocess.run(["git", "-c", "safe.directory=*", "-C", str(root), "ls-files", "-z", "--cached", "--others", "--exclude-standard"], capture_output=True)
    return sorted({os.fsdecode(n) for n in git.stdout.split(b"\0") if n}) if git.returncode == 0 else chatlinks.names(root, unread)


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="backslashreplace")                            # a file name that is not UTF-8
    sys.exit(main(sys.argv))
