#!/usr/bin/python3 -I
"""Ask a real D-Bus daemon who may own and call inputremapper.Control, under input-remapper's own policy file and under TGOS's (KI-108, D-076, E-154).

Usage, as root:  dbus-policy-cases.py REPO UPSTREAM_POLICY OUT_DIR ECHO [BROKER_BIN_DIR]
  REPO             the TGOS worktree (image/files/usr/share/dbus-1/system.d/inputremapper.Control.conf)
  UPSTREAM_POLICY  input-remapper's data/inputremapper.Control.conf (E-154: tag 2.2.1)
  OUT_DIR          where the outputs go; a summary is printed
  ECHO             dbus-test-tool (package dbus-tests), which owns a name and answers every call with an empty reply
  BROKER_BIN_DIR   optional: a folder with dbus-broker and dbus-broker-launch; the cases then run under dbus-broker too

The program starts itself again in a private mount namespace (unshare -m) and puts a made-up /etc/passwd and /etc/group over the real ones there: the group wheel with the
user tgos-admin, the group input with tgos-input, and tgos-other in no group but its own. Each bus is started from this system's /usr/share/dbus-1/system.conf (its default
policy: no name may be owned and no method called unless a file allows it) with its own listening socket and the policy file under test as the only file in system.d. Then each
user tries to own the name (dbus-test-tool echo --name=...) and to call the service's method "hello" (dbus-send), switched with setpriv. Nothing outside the namespace changes.
"""
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

NAME = "inputremapper.Control"
USERS = {"root": (0, 0, []), "tgos-admin": (4001, 4001, [4010]), "tgos-input": (4003, 4003, [4011]), "tgos-other": (4002, 4002, [])}
GROUPS = {"wheel": (4010, ["tgos-admin"]), "input-test": (4011, ["tgos-input"])}       # (Ubuntu's own group 10 is uucp: the made-up wheel has another number)


def as_user(user, cmd):
    if user == "root":
        return cmd
    uid, gid, groups = USERS[user]
    return ["setpriv", f"--reuid={uid}", f"--regid={gid}", f"--groups={','.join(map(str, groups))}" if groups else "--clear-groups", *cmd]


def bus_config(tmp: Path, policy: Path, listen: str) -> Path:
    text = Path("/usr/share/dbus-1/system.conf").read_text()
    for tag in ("user", "pidfile", "servicehelper", "listen"):
        text = re.sub(rf"<{tag}>.*?</{tag}>", "", text, flags=re.S)
    text = re.sub(r"<(fork|syslog|standard_system_servicedirs)/>", "", text)
    text = re.sub(r"<include[^>]*>.*?</include>|<includedir>.*?</includedir>", "", text, flags=re.S)
    (tmp / "system.d").mkdir(exist_ok=True)
    shutil.copy(policy, tmp / "system.d" / "inputremapper.Control.conf")
    text = text.replace("</busconfig>", f"  <listen>{listen}</listen>\n  <includedir>{tmp}/system.d</includedir>\n</busconfig>")
    (tmp / "bus.conf").write_text(text)
    return tmp / "bus.conf"


def cases(address: str, echo: str, out: list) -> dict:
    env = dict(os.environ, DBUS_SESSION_BUS_ADDRESS=address)
    result = {}
    for user in ("tgos-other", "tgos-input", "tgos-admin"):
        p = subprocess.run(["timeout", "2", *as_user(user, [echo, "echo", f"--name={NAME}"])], env=env, capture_output=True, text=True)
        owned = p.returncode == 124                                          # still serving when the time was up
        result[("own", user)] = owned
        out.append(f"$ {user}: dbus-test-tool echo --name={NAME}\nexit {p.returncode} {'(owned the name and served until stopped)' if owned else ''}\n{p.stdout}{p.stderr}")
    server = subprocess.Popen(as_user("root", [echo, "echo", f"--name={NAME}"]), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    time.sleep(1)
    result[("own", "root")] = server.poll() is None
    out.append(f"$ root: dbus-test-tool echo --name={NAME} (in the background)\n{'running' if server.poll() is None else 'ended: ' + server.stdout.read()}\n")
    for user in ("root", "tgos-admin", "tgos-input", "tgos-other"):
        cmd = ["dbus-send", f"--bus={address}", "--print-reply", f"--dest={NAME}", "/inputremapper/Control", f"{NAME}.hello", "string:tgos"]
        p = subprocess.run(as_user(user, cmd), capture_output=True, text=True, timeout=30)
        result[("call", user)] = p.returncode == 0 and "method return" in p.stdout
        out.append(f"$ {user}: {' '.join(cmd)}\nexit {p.returncode}\n{p.stdout}{p.stderr}")
    server.terminate()
    server.wait(timeout=10)
    return result


def run_daemon(tmp: Path, policy: Path, echo: str, out: list) -> dict:
    address = f"unix:abstract=tgos-test-{os.getpid()}-{tmp.name}"
    conf = bus_config(tmp, policy, address)
    daemon = subprocess.Popen(["dbus-daemon", f"--config-file={conf}", "--nofork", "--print-address"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    printed = daemon.stdout.readline().strip()
    out.append(f"dbus-daemon: {subprocess.run(['dbus-daemon', '--version'], capture_output=True, text=True).stdout.splitlines()[0]}, listening at {printed}\n")
    try:
        return cases(printed, echo, out)
    finally:
        daemon.terminate()
        out.append(f"dbus-daemon's own messages: {daemon.communicate(timeout=10)[1].strip() or '(none)'}\n")


def run_broker(tmp: Path, policy: Path, echo: str, broker: Path, out: list) -> dict:
    path = tmp / "bus.socket"
    conf = bus_config(tmp, policy, f"unix:path={path}")
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.bind(str(path))
    os.chmod(path, 0o666)
    sock.listen(16)
    os.set_inheritable(sock.fileno(), True)
    pid = os.fork()
    if pid == 0:                                                              # as systemd's socket activation hands it over: the socket is descriptor 3
        os.dup2(sock.fileno(), 3)
        os.environ.update(LISTEN_FDS="1", LISTEN_PID=str(os.getpid()), DBUS_SYSTEM_BUS_ADDRESS=f"unix:path={path}")      # (the launcher talks to its own bus)
        os.execv(str(broker / "dbus-broker-launch"), [str(broker / "dbus-broker-launch"), "--scope=system", f"--config-file={conf}"])
    sock.close()
    time.sleep(2)
    out.append(f"dbus-broker-launch: {subprocess.run([str(broker / 'dbus-broker-launch'), '--version'], capture_output=True, text=True).stdout.strip()}, at unix:path={path}\n")
    try:
        return cases(f"unix:path={path}", echo, out)
    finally:
        os.kill(pid, 15)
        os.waitpid(pid, 0)


def inside(repo: Path, upstream: Path, out_dir: Path, echo: str, broker: Path | None):
    tmp = Path(tempfile.mkdtemp(prefix="tgos-dbus-"))
    os.chmod(tmp, 0o755)
    for name, text in (("passwd", "".join(f"{u}:x:{uid}:{gid}::/nonexistent:/usr/sbin/nologin\n" for u, (uid, gid, _) in USERS.items() if u != "root")),
                       ("group", "".join(f"{u}:x:{gid}:\n" for u, (_, gid, _) in USERS.items() if u != "root")
                        + "".join(f"{g}:x:{gid}:{','.join(members)}\n" for g, (gid, members) in GROUPS.items()))):
        (tmp / name).write_text(Path(f"/etc/{name}").read_text() + text)
        subprocess.run(["mount", "--bind", str(tmp / name), f"/etc/{name}"], check=True)
    journal = None
    if broker:                                                                # dbus-broker-launch starts /usr/bin/dbus-broker and logs to the journal's socket
        subprocess.run(["mount", "-t", "overlay", "overlay", "-o", f"lowerdir={broker}:/usr/bin", "/usr/bin"], check=True)
        subprocess.run(["mount", "-t", "tmpfs", "tgos-test", "/run"], check=True)
        Path("/run/systemd/journal").mkdir(parents=True)
        journal = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        journal.bind("/run/systemd/journal/socket")
        journal.setblocking(False)
    policies = {"input-remapper-2.2.1": upstream, "tgos": repo / "image/files/usr/share/dbus-1/system.d/inputremapper.Control.conf"}
    table = {}
    for bus in ["dbus-daemon"] + (["dbus-broker"] if broker else []):
        for label, policy in policies.items():
            out = []
            work = tmp / f"{bus}-{label}"
            work.mkdir()
            os.chmod(work, 0o755)
            table[bus, label] = run_daemon(work, policy, echo, out) if bus == "dbus-daemon" else run_broker(work, policy, echo, Path("/usr/bin"), out)
            if journal:                                                       # what dbus-broker wrote to the journal
                lines = []
                while True:
                    try:
                        lines.append(journal.recv(65536).decode(errors="replace"))
                    except BlockingIOError:
                        break
                messages = [m for entry in lines for m in re.findall(r"^MESSAGE=(.*)$", entry, re.M)]
                out.append("dbus-broker's messages to the journal:\n" + ("\n".join(messages) or "(none)") + "\n")
            (out_dir / f"{bus}-{label}.txt").write_text("\n".join(out))
    print("Who may own inputremapper.Control and call its method hello (yes = the bus let it through)")
    print(f"{'bus':12} {'policy file':22} " + " ".join(f"{k[0]} {k[1]:>10}" for k in next(iter(table.values()))))
    for (bus, label), res in table.items():
        print(f"{bus:12} {label:22} " + " ".join(f"{'yes' if v else 'no':>{len(k[0]) + 11}}" for k, v in res.items()))


def main(argv):
    if len(argv) not in (5, 6):
        print(__doc__, file=sys.stderr)
        return 2
    repo, upstream, out, echo = Path(argv[1]).resolve(), Path(argv[2]).resolve(), Path(argv[3]).resolve(), str(Path(argv[4]).resolve())
    broker = Path(argv[5]).resolve() if len(argv) == 6 else None
    if os.environ.get("TGOS_DBUS_CASES_INSIDE") != "1":
        if os.geteuid() != 0:
            print("run as root: it needs a private mount namespace and setpriv", file=sys.stderr)
            return 2
        out.mkdir(parents=True, exist_ok=True)
        return subprocess.run(["unshare", "-m", "--propagation", "private", sys.executable, "-I", os.path.abspath(__file__), *argv[1:]],
                              env=dict(os.environ, TGOS_DBUS_CASES_INSIDE="1")).returncode
    inside(repo, upstream, out, echo, broker)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
