"""A PC on which polkit decides, for test_polkit_people.py: the real polkitd and the real D-Bus with TGOS's own polkit files, several people, and the screen that passes from one to the other.

Real: polkitd (with its duktape), dbus-daemon, pkcheck, polkit-agent-helper-1 and PAM with a password for each person, and `/usr/libexec/tgos/tgos-mode` with a made-up /boot.
Made up here:
  * the accounts, and what logind says about them (its files in /run/systemd), for there is no logind in a container;
  * where systemd put a program (/proc/PID/cgroup is covered), from which libsystemd reads whose it is;
  * pkexec, where its package is missing: `pkexec()` picks the action by the notes in the .policy files, asks polkit about the program that called it, as pkexec does, and runs the command as root after a yes;
  * the desktop's password window: `agent` is what the window is for polkit, without the window.

Everything runs in namespaces of its own, on a copy of the root folder that is thrown away (overlayfs in memory): nothing outside is changed. It needs root with CAP_SYS_ADMIN.
`PC(...)` starts it, and each of its calls runs in there (class Inside)."""
from __future__ import annotations

import ctypes
import json
import os
import queue
import re
import select
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import xml.etree.ElementTree as ET
from pathlib import Path

PEOPLE = {"anna": 2001, "ben": 2002, "carl": 2003}
WORD = "word-of-{}"
POLKITD = ("/usr/lib/polkit-1/polkitd", "/usr/libexec/polkit-1/polkitd")
HELPER = ("/usr/lib/polkit-1/polkit-agent-helper-1", "/usr/libexec/polkit-1/polkit-agent-helper-1")
ADMINS = 'polkit.addAdminRule(function(action, subject) { return ["unix-group:wheel"]; });\n'            # Fedora's 50-default.rules: the administrators are the group wheel
AUTHORITY = ("org.freedesktop.PolicyKit1", "/org/freedesktop/PolicyKit1/Authority", "org.freedesktop.PolicyKit1.Authority")
PATH = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin"}
APART = ["unshare", "--mount", "--pid", "--fork", "--kill-child", "--mount-proc", "--propagation", "private"]


def missing() -> str:
    """Why this cannot run here, or ""."""
    if os.geteuid() != 0:
        return "needs root"
    for program in ("unshare", "dbus-daemon", "pkcheck", "setpriv", "busctl", "openssl"):
        if not shutil.which(program):
            return f"needs {program}"
    if not (first(POLKITD) and first(HELPER)):
        return "needs polkitd"
    if subprocess.run([*APART, "sh", "-c", "mount -t tmpfs x /run && cd /run && mkdir a b c && mount -t overlay -o lowerdir=/,upperdir=a,workdir=b x c"], capture_output=True).returncode:
        return "needs CAP_SYS_ADMIN and overlayfs"
    return ""


def first(paths) -> str:
    return next((p for p in paths if os.path.exists(p)), "")


class PC:
    """Outside: hands every call to the process inside, as one line of JSON."""

    def __init__(self, repo: Path, folders: dict | None = None, extra: dict | None = None):
        """`folders`: {folder here: where it stands on the PC}. `extra`: {path: text} of further files, for example a rules file of the base."""
        self.room = tempfile.TemporaryDirectory()                                   # stays empty: a file system in memory is mounted there, for the process inside only
        self.p = subprocess.Popen([*APART, os.path.realpath(sys.executable), "-I", __file__, "inside"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.call("begin", self.room.name, str(repo), {str(k): v for k, v in (folders or {}).items()}, extra or {})

    def call(self, name, *args, **words):
        self.p.stdin.write(json.dumps([name, args, words]) + "\n")
        self.p.stdin.flush()
        ready, _, _ = select.select([self.p.stdout], [], [], 60)
        line = self.p.stdout.readline() if ready else ""
        assert line, f"{name}: no answer from the PC"
        ok, answer = json.loads(line)
        assert ok, f"{name}: {answer}"
        return answer

    def __getattr__(self, name):
        return lambda *args, **words: self.call(name, *args, **words)

    def end(self):
        self.p.stdin.close()
        try:
            self.p.wait(10)
        except subprocess.TimeoutExpired:
            self.p.kill()
            self.p.wait()
        self.room.cleanup()


# --- inside -----------------------------------------------------------------------------------------------------------------------------
def run(*cmd, **more) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=30, **more)


def until(what, seconds: float = 15):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if found := what():
            return found
        time.sleep(0.02)
    raise RuntimeError("waited in vain: " + Path("/run/lab/log").read_text()[-3000:])


class Inside:
    def __init__(self):
        self.programs: dict[str, subprocess.Popen] = {}
        self.asked: dict[str, tuple] = {}
        self.windows: dict[str, tuple] = {}
        self.services: list = []

    def begin(self, room, repo, folders, extra):
        new = Path(room, "root")
        run("mount", "-t", "tmpfs", "tmpfs", room, check=True)
        for d in ("up", "work", "root"):
            Path(room, d).mkdir()
        run("mount", "-t", "overlay", "-o", f"lowerdir=/,upperdir={room}/up,workdir={room}/work", "overlay", str(new), check=True)
        run("mount", "-t", "tmpfs", "-o", "mode=755", "tmpfs", f"{new}/run", check=True)
        for d in ("proc", "dev", "sys"):
            run("mount", "--rbind", f"/{d}", f"{new}/{d}", check=True)
        repo, polkit = Path(repo), new / "usr/share/polkit-1"
        for old in [*(polkit / "rules.d").glob("*"), *(new / "etc/polkit-1/rules.d").glob("*"), *(polkit / "actions").glob("*")]:
            if old.name != "org.freedesktop.policykit.policy":                                                  # polkit's own: pkexec's question for any program
                old.unlink()
        for d in ("rules.d", "actions"):
            for f in (repo / "image/files/usr/share/polkit-1" / d).glob("*"):
                shutil.copyfile(f, polkit / d / f.name)
        (polkit / "rules.d/50-default.rules").write_text(ADMINS)
        text = (repo / "packaging/dashboard/org.tgos.dashboard.policy").read_text()                             # as packaging/dashboard/install.sh does
        (polkit / "actions/org.tgos.dashboard.policy").write_text(text.replace("@TGOS_BIN@", "/usr/bin/tgos").replace("@LIBEXECDIR@", "/usr/libexec"))
        shutil.copytree(repo / "src/tgos", new / "usr/lib/tgos/src/tgos")
        (new / "usr/libexec/tgos").mkdir(parents=True)
        shutil.copy(repo / "image/files/usr/libexec/tgos/tgos-mode", new / "usr/libexec/tgos/tgos-mode")
        for src, dst in folders.items():
            shutil.copytree(src, new / dst.lstrip("/"), symlinks=True, dirs_exist_ok=True)
        for path, text in extra.items():
            (new / path.lstrip("/")).write_text(text)
        me = Path(__file__).read_text()
        os.chroot(new)
        os.chdir("/")
        for d in ("dbus", "lab", *(f"systemd/{x}" for x in ("sessions", "users", "seats", "machines"))):
            os.makedirs(f"/run/{d}")
        Path("/run/lab/agent.py").write_text(me)
        Path("/etc/pam.d/polkit-1").write_text("auth required pam_unix.so\naccount required pam_unix.so\npassword required pam_deny.so\nsession required pam_permit.so\n")
        with open("/etc/passwd", "a") as f:
            f.writelines(f"{n}:x:{u}:{u}::/nonexistent:/bin/bash\n" for n, u in PEOPLE.items())
        with open("/etc/shadow", "a") as f:
            f.writelines(f"{n}:{run('openssl', 'passwd', '-6', WORD.format(n), check=True).stdout.strip()}:20000:0:99999:7:::\n" for n in PEOPLE)
        self.groups = re.sub(r"^wheel:.*\n", "", Path("/etc/group").read_text(), flags=re.M) + "".join(f"{n}:x:{u}:\n" for n, u in PEOPLE.items())
        self.administrators("anna", "carl")
        log = open("/run/lab/log", "w")
        self.services.append(subprocess.Popen(["dbus-daemon", "--system", "--nofork", "--nopidfile"], stdout=log, stderr=log))
        until(lambda: os.path.exists("/run/dbus/system_bus_socket"))
        self.services.append(subprocess.Popen(["setpriv", "--reuid=polkitd", "--regid=polkitd", "--init-groups", first(POLKITD)], stdout=log, stderr=log))
        until(lambda: run("pkcheck", "--action-id", "org.freedesktop.policykit.exec", "--process", "1").returncode == 0)           # root is never asked

    # --- the people
    def administrators(self, *names):
        """The members of wheel from now on, as `gpasswd` writes them."""
        with open("/etc/group", "w") as f:
            f.write(self.groups + f"wheel:x:2010:{','.join(names)}\n")

    def screen(self, front, *behind, locked=(), network=()):
        """`front` is at the screen, `behind` have a desktop that goes on in the background, `network` are logged in over SSH. The desktop's session has the person's name, the other one `sshNAME` (letters and digits only, or libsystemd does not take it)."""
        sessions = [(n, n, n == front) for n in (front, *behind) if n] + [(f"ssh{n}", n, True) for n in network]
        for d in ("sessions", "users"):
            for f in Path("/run/systemd", d).iterdir():
                f.unlink()
        for name, who, active in sessions:
            seat = "" if name.startswith("ssh") else "SEAT=seat0\nVTNR=2\n"
            self.note(f"sessions/{name}", f"UID={PEOPLE[who]}\nUSER={who}\nACTIVE={active:d}\nSTATE={'active' if active else 'online'}\nREMOTE={not seat:d}\nCLASS=user\nTYPE={'wayland' if seat else 'tty'}\n{seat}LOCKED_HINT={who in locked:d}\n")
        for who in {w for _, w, _ in sessions}:
            mine = [(n, a) for n, w, a in sessions if w == who]
            self.note(f"users/{PEOPLE[who]}", f"NAME={who}\nSTATE={'active' if any(a for _, a in mine) else 'online'}\nDISPLAY={mine[0][0]}\nSESSIONS={' '.join(n for n, _ in mine)}\n")
        time.sleep(0.1)

    @staticmethod
    def note(name, text):
        new = Path("/run/systemd", name + ".new")
        new.write_text(text)
        new.rename(Path("/run/systemd", name))

    # --- programs
    def spawn(self, who, *cmd, ssh=False, **more) -> subprocess.Popen:
        """In the place that systemd gives it: below the person's own systemd, like everything on Plasma's desktop, or in the session of a login over SSH."""
        u = str(PEOPLE[who])
        p = subprocess.Popen(["sh", "-c", 'read x; exec "$@"', "sh", "setpriv", f"--reuid={u}", f"--regid={u}", "--init-groups", *cmd], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1, env=PATH, **more)
        place = Path(f"/run/lab/place-{p.pid}")
        inner = f"session-ssh{who}.scope" if ssh else f"user@{u}.service/app.slice/app-lab-{p.pid}.scope"
        place.write_text("".join(f"{n}:/user.slice/user-{u}.slice/{inner}\n" for n in ("0:", "1:name=systemd")))
        run("mount", "--bind", str(place), f"/proc/{p.pid}/cgroup", check=True)
        p.stdin.write("go\n")
        return p

    def program(self, name, who, ssh=False):
        """A program of that person that keeps running, the dashboard for example."""
        self.programs[name] = p = self.spawn(who, "sleep", "1000", ssh=ssh)
        until(lambda: os.stat(f"/proc/{p.pid}").st_uid == PEOPLE[who] and b"sleep" in Path(f"/proc/{p.pid}/cmdline").read_bytes()[:6])

    def bus(self, who, method, session):
        """The person asks polkitd itself about a session's kept answers."""
        p = self.spawn(who, "busctl", "--system", "--json=short", "call", *AUTHORITY, method, "(sa{sv})", "unix-session", "1", "session-id", "s", session)
        return p.communicate(timeout=20)[0].strip()

    # --- pkexec
    @staticmethod
    def action(argv) -> str:
        """pkexec takes the action whose .policy file names the program, and its first argument where the file names one too."""
        found = {}
        for f in Path("/usr/share/polkit-1/actions").glob("*.policy"):
            for a in ET.parse(f).getroot().iter("action"):
                notes = {n.get("key", "").rpartition(".")[2]: n.text for n in a.iter("annotate")}
                if notes.get("path") == argv[0] and notes.get("argv1") in (None, *argv[1:2]):
                    found["argv1" in notes] = a.get("id")
        return found.get(True) or found.get(False) or "org.freedesktop.policykit.exec"

    def check(self, name, action, details, ask=True) -> subprocess.Popen:
        pid = self.programs[name].pid
        start, uid = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[19], os.stat(f"/proc/{pid}").st_uid
        return subprocess.Popen(["pkcheck", "--action-id", action, "--process", f"{pid},{start},{uid}", *(["-u"] if ask else []), *[w for k, v in details.items() for w in ("--detail", k, v)]],
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

    def says(self, name, action, **details) -> str:
        """polkit's answer for that program without a question: "yes", "no" or "password"."""
        p = self.check(name, action, details, ask=False)
        out = p.communicate(timeout=20)[0]
        if p.returncode not in (0, 1, 2) or "GDBus.Error" in out:
            raise RuntimeError(out)
        return ("yes", "no", "password")[p.returncode]

    def pkexec(self, name, *argv, window=""):
        """The program runs `pkexec ARGV`. With `window` (the person whose window has to open) this waits for the question and returns it; without, for the end: [exit code, what was printed]."""
        self.asked[name] = (self.check(name, self.action(argv), {"command_line": " ".join(argv)}), argv)
        return self.question(window) if window else self.answer(name)

    def answer(self, name):
        """How the last pkexec of that program ended. 127 and 126 are pkexec's own."""
        p, argv = self.asked[name]
        out = p.communicate(timeout=20)[0]
        if p.returncode:
            return [126 if p.returncode == 3 else 127, out]
        done = run(*argv, env={**PATH, "PKEXEC_UID": str(os.stat(f"/proc/{self.programs[name].pid}").st_uid)}, stdin=subprocess.DEVNULL)
        return [done.returncode, done.stdout + done.stderr]

    def waits(self, name) -> bool:
        return self.asked[name][0].poll() is None

    # --- the desktop's password window
    def desktop(self, who):
        p, lines = self.spawn(who, os.path.realpath(sys.executable), "-I", "/run/lab/agent.py", "agent", who), queue.Queue()
        threading.Thread(target=lambda: [lines.put(x) for x in p.stdout], daemon=True).start()
        self.windows[who] = (p, lines)
        if (said := lines.get(timeout=15).strip()) != '"ready"':
            raise RuntimeError(said)

    def question(self, who, wait=15):
        """The next thing that the window of that person shows: {text, people}, or None after `wait` seconds."""
        try:
            return json.loads(self.windows[who][1].get(timeout=wait))
        except queue.Empty:
            return None

    def types(self, who, as_whom, word=None) -> bool:
        """Into the window of `who`: a password for the account `as_whom`. Returns whether PAM and polkitd took it."""
        self.windows[who][0].stdin.write(json.dumps([as_whom, word or WORD.format(as_whom)]) + "\n")
        return self.question(who)["accepted"]

    def logs_out(self, who):
        self.windows.pop(who)[0].kill()

    # --- what the next start is
    def next_start(self) -> str:
        """GRUB's own file, not what tgos-mode says."""
        found = re.search(rb"^next_entry=(.*)$", Path("/boot/grub2/grubenv").read_bytes(), re.M)
        return found[1].decode() if found else "the usual entry"


def serve():
    here = Inside()
    for line in sys.stdin:
        name, args, words = json.loads(line)
        try:
            out = [True, getattr(here, name)(*args, **words)]
        except Exception as exc:  # noqa: BLE001 - the test outside shows it
            out = [False, f"{type(exc).__name__}: {exc}"]
        if name == "begin" and out[0]:
            out[1] = None
        print(json.dumps(out), flush=True)


# --- a password window without the window, as the person ----------------------------------------------------------------------------------
def agent(session):
    """Registers with polkitd for the session, prints each question, and gives a typed password to polkit's own helper. D-Bus by libsystemd, so that no other package is needed."""
    sd, libc = ctypes.CDLL("libsystemd.so.0"), ctypes.c_char_p
    bus, cookie, question = ctypes.c_void_p(), [], []

    def read(m, kind=b"s"):
        out = (ctypes.c_char_p if kind == b"s" else ctypes.c_uint32)()
        sd.sd_bus_message_read_basic(m, ctypes.c_char(kind), ctypes.byref(out))
        return out.value.decode() if kind == b"s" else out.value

    def enter(m, kind, what):
        return sd.sd_bus_message_enter_container(m, ctypes.c_char(kind), what)

    @ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)
    def called(m, _data, _error):
        m = ctypes.c_void_p(m)
        sd.sd_bus_message_get_member.restype = libc
        if sd.sd_bus_message_get_member(m) == b"CancelAuthentication":
            print(json.dumps("taken back"), flush=True)
            return sd.sd_bus_reply_method_return(m, None)
        _action, text, _icon = read(m), read(m), read(m)
        sd.sd_bus_message_skip(m, b"a{ss}")
        cookie[:], people = [read(m)], []
        enter(m, b"a", b"(sa{sv})")
        while enter(m, b"r", b"sa{sv}") > 0:
            read(m), enter(m, b"a", b"{sv}"), enter(m, b"e", b"sv"), read(m), enter(m, b"v", b"u")
            people.append(read(m, b"u"))
            for _ in range(4):
                sd.sd_bus_message_exit_container(m)
        sd.sd_bus_message_ref.restype = ctypes.c_void_p
        question[:] = [ctypes.c_void_p(sd.sd_bus_message_ref(m))]
        print(json.dumps({"text": text, "people": sorted(n for n, u in PEOPLE.items() if u in people)}), flush=True)
        return 1

    if sd.sd_bus_open_system(ctypes.byref(bus)) < 0 or sd.sd_bus_add_object(bus, None, b"/lab/agent", called, None) < 0:
        sys.exit("no bus")
    words = [w.encode() for w in AUTHORITY]
    if (rc := sd.sd_bus_call_method(bus, *words, b"RegisterAuthenticationAgent", None, None, b"(sa{sv})ss", b"unix-session", 1, b"session-id", b"s", session.encode(), b"C", b"/lab/agent")) < 0:
        sys.exit(f"polkitd does not take the window: {os.strerror(-rc)}")
    print(json.dumps("ready"), flush=True)
    while True:
        while sd.sd_bus_process(bus, None) > 0:
            pass
        ready, _, _ = select.select([sd.sd_bus_get_fd(bus), 0], [], [])
        if 0 in ready:
            line = os.read(0, 4096).decode()
            if not line:
                return
            who, word = json.loads(line)
            p = subprocess.run([first(HELPER), who], input=f"{cookie[0]}\n{word}\n", capture_output=True, text=True, timeout=20)
            print(json.dumps({"accepted": p.returncode == 0}), flush=True)
            sd.sd_bus_reply_method_return(question[0], None)


if __name__ == "__main__":
    serve() if sys.argv[1] == "inside" else agent(sys.argv[2])
