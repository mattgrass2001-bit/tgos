"""systemd's services for containers, virtual machines, images and disks answer root only, and no socket of the base is open to programs that nobody has read (KI-311, D-263). The VM case is
systemds-services-for-containers."""
import importlib.util
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
CHECK = REPO / "image/build/sockets-check.py"
OURS = REPO / "image/files/usr/lib/systemd/system"
spec = importlib.util.spec_from_file_location("sockets_check", CHECK)
sc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sc)
LIB, ETC = "usr/lib/systemd/system", "etc/systemd/system"


@pytest.fixture
def base(tmp_path):
    """The nine units as systemd has them, with TGOS's drop-ins, and one open socket that was read. More files are added by their paths; None takes one away."""
    def write(name: str, text: str | None):
        p = tmp_path / name
        p.parent.mkdir(parents=True, exist_ok=True)
        if text is None:
            p.unlink()
        elif text.startswith("->"):
            p.unlink(missing_ok=True)
            p.symlink_to(text[2:])
        else:
            p.write_text(text)
    for unit, path in sc.ROOT_ONLY.items():
        write(f"{LIB}/{unit}", f"[Unit]\nDescription=x\n[Socket]\nListenStream={path}\nSymlinks=/run/x\nSocketMode=0666\n")
        write(f"{LIB}/{unit}.d/50-tgos-root-only.conf", (OURS / f"{unit}.d/50-tgos-root-only.conf").read_text())
    for unit in sc.GENERATED:
        write(f"{LIB}/{unit}.d/50-tgos-root-only.conf", (OURS / f"{unit}.d/50-tgos-root-only.conf").read_text())
    write(f"{LIB}/graphical.target", "[Unit]\nRequires=multi-user.target\nWants=display-manager.service\n")
    write(f"{LIB}/multi-user.target", "[Unit]\nRequires=basic.target\n")
    write(f"{LIB}/basic.target", "[Unit]\nWants=sockets.target\n")
    write(f"{LIB}/sockets.target", "[Unit]\n")
    write(f"{LIB}/cups.socket", "[Socket]\nListenStream=/run/cups/cups.sock\n")
    write(f"{LIB}/sshd.socket", "[Socket]\nListenStream=22\n")

    def more(files: dict):
        for name, text in files.items():
            write(name, text)
        return tmp_path
    return more


READ = {"cups.socket": "on", "sshd.socket": "off"}
OPEN = "[Socket]\nListenStream=/run/new\n"


@pytest.mark.parametrize("files", [
    {}, {f"{LIB}/new.socket": OPEN + "SocketMode=0600\n"}, {f"{LIB}/new.socket": OPEN + "SocketMode=0660\nSocketGroup=games\n"}, {f"{LIB}/new.socket": OPEN, f"{LIB}/new.socket.d/a.conf": "[Socket]\nSocketMode=0600\n"},
    {f"{LIB}/new.socket": OPEN, f"{ETC}/new.socket": "->/dev/null"}, {f"{LIB}/new.socket": OPEN, f"{LIB}/new.socket.d/a.conf": "[Socket]\nListenStream=\n"}, {f"{LIB}/new.socket": "[Socket]\nListenNetlink=audit 1\n"},
    {f"{ETC}/sockets.target.wants/cups.socket": "->/usr/lib/systemd/system/cups.socket"}, {f"{LIB}/new.socket": "[Unit]\nListenStream=/run/x\n[Socket]\nListenStream=/run/new\nSocketMode=644\n"},
    {f"{LIB}/new.socket": OPEN + "SocketMode=0600\nSocketMode=\n"}, {f"{LIB}/new.socket": OPEN + "SocketMode=0600\nSocketMode=0100666\nSocketMode=rw\n"}, {f"{LIB}/new.socket": OPEN, f"{ETC}/new.socket": ""},
    {f"{LIB}/new.socket": OPEN + "SocketMode=0600\n", f"{LIB}/new.socket.d/a.conf": "SocketMode=0666\n[Install]\nSocketMode=0666\n"},
    {f"{LIB}/new-a.socket": OPEN, f"{LIB}/new-.socket.d/z.conf": "[Socket]\nSocketMode=0666\n", f"{LIB}/new-a.socket.d/z.conf": "[Socket]\nSocketMode=0600\n"},
    {f"{LIB}/new-a.socket": OPEN, f"{ETC}/new-.socket.d/z.conf": "[Socket]\nSocketMode=0600\n", f"{LIB}/new-a.socket.d/z.conf": "[Socket]\nSocketMode=0666\n"},
    {f"{LIB}/off.service": "[Unit]\nWants=sshd.socket\n", f"{LIB}/off.target.wants/sshd.socket": "->../sshd.socket"},
], ids=["as built", "root's", "a group's", "closed by a drop-in", "masked", "listens nowhere", "the kernel's", "one that was on", "readable", "an empty mode, which systemd passes over", "modes that systemd passes over", "masked by an empty file",
        "a drop-in without its section", "the more exact name in one folder", "/etc before the more exact name", "wanted by what is off itself"])
def test_a_base_that_was_read_passes(base, files):
    assert sc.check(base(files), READ) == []


@pytest.mark.parametrize("files, says", [
    ({f"{LIB}/new.socket": OPEN}, "/run/new (new.socket, off)"),
    ({f"{LIB}/new.socket": OPEN, f"{LIB}/sockets.target.wants/new.socket": "->../new.socket"}, "/run/new (new.socket, on)"),
    ({f"{LIB}/new.socket": OPEN + "SocketMode=0622\n"}, "/run/new"), ({f"{LIB}/new.socket": OPEN + "SocketMode=0660\nSocketGroup=wheel\n"}, "/run/new"),
    ({f"{LIB}/new.socket": "[Socket]\nListenStream=@new\nSocketMode=0600\n"}, "@new"), ({f"{LIB}/new.socket": "[Socket]\nListenDatagram=0.0.0.0:99\nSocketMode=0600\n"}, "0.0.0.0:99"),
    ({f"{LIB}/new.socket": OPEN + "SocketMode=0600\n", f"{ETC}/new.socket.d/z.conf": "[Socket]\nSocketMode=0666\n"}, "/run/new"),
    ({f"{LIB}/new-a.socket": OPEN + "SocketMode=0600\n", f"{LIB}/new-.socket.d/z.conf": "[Socket]\nSocketMode=0666\n"}, "/run/new"),
    ({f"{ETC}/new.socket": OPEN}, "/run/new"), ({f"{LIB}/new@.socket": "[Socket]\nListenFIFO=/run/%i\n"}, "/run/%i (new@.socket"),
    ({f"{LIB}/new.socket": "[Socket]\nListenStream=/run/a \\\n b\n"}, "/run/a"),
    ({f"{ETC}/sockets.target.wants/sshd.socket": "->/usr/lib/systemd/system/sshd.socket"}, "22 (sshd.socket, on)"),
    ({f"{ETC}/multi-user.target.upholds/sshd.socket": "->/usr/lib/systemd/system/sshd.socket"}, "22 (sshd.socket, on)"), ({f"{ETC}/multi-user.target.requires/sshd.socket": "->/usr/lib/systemd/system/sshd.socket"}, "(sshd.socket, on)"),
    ({f"{ETC}/multi-user.target.wants/a.service": "->/usr/lib/systemd/system/a.service", f"{LIB}/a.service": "[Unit]\nWants=b.service sshd.socket\n"}, "(sshd.socket, on)"),
    ({f"{LIB}/multi-user.target.d/a.conf": "[Unit]\nRequires=sshd.socket\n"}, "(sshd.socket, on)"),
    ({f"{ETC}/display-manager.service": "->/usr/lib/systemd/system/login.service", f"{LIB}/login.service": "[Service]\nSockets=sshd.socket\n"}, "(sshd.socket, on)"),
    ({f"{ETC}/display-manager.service": "->/usr/lib/systemd/system/login.service", f"{LIB}/login.service": "[Unit]\n", f"{LIB}/login.service.wants/sshd.socket": "->../sshd.socket"}, "(sshd.socket, on)"),
    ({f"{LIB}/new@.socket": OPEN, f"{ETC}/sockets.target.wants/new@one.socket": "->/usr/lib/systemd/system/new@.socket"}, "/run/new (new@.socket, on)"),
    ({f"{LIB}/new.socket": "[Socket]\n# a comment \\\nListenStream=/run/new\n"}, "/run/new"), ({f"{LIB}/new.socket": "[Socket]\nListenStream=/run/a \\\n; a comment\n b\n"}, "/run/a   b"),
    ({"usr/local/lib/systemd/system/new.socket": OPEN}, "/run/new"), ({f"{LIB}/new.socket": "[Socket]\nListenSequentialPacket=/run/new\n"}, "/run/new"), ({f"{LIB}/new.socket": "[Socket]\nListenMessageQueue=/new\n"}, "/new"),
    ({f"{LIB}/new.socket": "[Socket]\nListenStream=[::]:99\nSocketMode=0600\n"}, "[::]:99"), ({f"{LIB}/new.socket": "[Socket]\nListenStream = 99\nSocketMode=0600\n"}, "99 (new.socket"),
], ids=["a new one", "one that is on", "writable", "for the administrator's group", "a name without a file", "the network", "opened by a drop-in", "by a drop-in for a family", "in /etc", "a template", "two lines", "switched on", "switched on elsewhere", "required", "wanted by a service that is on", "by a drop-in of a target", "by the login screen's sockets", "by the login screen's folder", "an instance that is on",
        "a comment that ends in a backslash", "a comment inside a long line", "in /usr/local", "packets", "a message queue", "the network, IPv6", "blanks"])
def test_an_open_socket_that_nobody_has_read_stops_the_build(base, files, says):
    found = sc.check(base(files), READ)
    assert len(found) == 1 and says in found[0] and "nobody has read" in found[0], found


def test_a_drop_in_for_all_sockets_opens_root_s_too(base):
    found = sc.check(base({f"{LIB}/new.socket": OPEN + "SocketMode=0600\n", f"{LIB}/socket.d/z.conf": "[Socket]\nSocketMode=0666\n"}), READ)
    assert len(found) == 1 + len(sc.ROOT_ONLY) + len(sc.GENERATED) and any("/run/new" in f for f in found)


UNIT, SSH = "systemd-machined.socket", "sshd-unix-local.socket"


@pytest.mark.parametrize("files, says", [
    ({f"{LIB}/{UNIT}.d/50-tgos-root-only.conf": None}, "has the mode 0666"), ({f"{ETC}/{UNIT}.d/50-tgos-root-only.conf": ""}, "has the mode 0666"),
    ({f"{LIB}/{UNIT}.d/60-new.conf": "[Socket]\nSocketMode=0660\n"}, "has the mode 0660"), ({f"{LIB}/{UNIT}.d/60-new.conf": "[Socket]\nListenStream=/run/other\n"}, "/run/other"),
    ({f"{LIB}/{UNIT}": None}, "is not there any more"), ({f"{ETC}/{UNIT}": "->/dev/null"}, "is switched off"), ({f"{ETC}/{UNIT}": ""}, "is switched off"), ({f"{LIB}/{UNIT}": "[Socket]\nListenStream=/run/other\n"}, "it was at /run/systemd/machine/io.systemd.Machine"),
    ({f"{LIB}/{UNIT}.d/60-new.conf": "[Socket]\nSocketUser=somebody\n"}, "belongs to somebody"),
    ({f"{LIB}/{SSH}.d/50-tgos-root-only.conf": None}, "has the mode 0666"), ({f"{ETC}/{SSH}.d/50-tgos-root-only.conf": ""}, "has the mode 0666"), ({f"{LIB}/{SSH}.d/60-new.conf": "[Socket]\nListenStream=22\n"}, "/run/ssh-unix-local/socket, 22"),
    ({f"{LIB}/{SSH}": "[Socket]\nListenStream=/run/other\n"}, "listens at /run/other"),
], ids=["without the drop-in", "with the owner's empty file", "another mode", "one more door", "gone", "masked", "masked by an empty file", "elsewhere", "somebody else's", "sshd's without the drop-in", "sshd's with the owner's empty file", "one more door to sshd", "sshd's with a file now"])
def test_what_only_root_may_ask_stays_so(base, files, says):
    found = sc.check(base(files), READ)
    assert len(found) == 1 and (SSH if any(SSH in name for name in files) else UNIT) in found[0] and says in found[0], found


def test_the_drop_ins_and_the_list():
    for unit in sc.ROOT_ONLY | sc.GENERATED:
        text = (OURS / f"{unit}.d/50-tgos-root-only.conf").read_text()
        assert [line for line in text.splitlines() if line and not line.startswith("#")] == ["[Socket]", "SocketMode=0600"] and f"sudo touch /etc/systemd/system/{unit}.d/50-tgos-root-only.conf" in text
    assert {p.parent.name.removesuffix(".d") for p in OURS.glob("*/50-tgos-root-only.conf")} == set(sc.ROOT_ONLY) | set(sc.GENERATED)
    lines = [line.split(None, 2) for line in sc.LIST.read_text().splitlines() if line and not line.startswith("#")]
    assert all(len(line) == 3 and line[0].endswith(".socket") and line[1] in ("on", "off") for line in lines) and len({line[0] for line in lines}) == len(lines) and not {line[0] for line in lines} & set(sc.ROOT_ONLY)


def test_the_build_runs_it_after_the_packaging_hooks(base):
    build = (REPO / "image/build/build.sh").read_text()
    assert build.index('bash "$inst" /') < build.index('\npython3 "$CTX/image/build/sockets-check.py"\n') < build.index("# --- 8. self-checks")
    assert not re.search(r"^[^#\n]*sockets-check\.py.*\|\|", build, re.M)
    root = base({f"{LIB}/sshd.socket": None})
    ran = subprocess.run([sys.executable, "-I", CHECK, "--root", root], capture_output=True, text=True)
    assert ran.returncode == 0 and "was read" in ran.stdout
    ran = subprocess.run([sys.executable, "-I", CHECK, "--root", base({f"{LIB}/new.socket": OPEN})], capture_output=True, text=True)
    assert ran.returncode == 1 and "new.socket" in ran.stderr and not ran.stdout
