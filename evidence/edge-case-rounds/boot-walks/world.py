"""A PC with an /etc for every entry of the boot menu, the real tgos-failed-updates (0.1.10's or this one's, per entry), greenboot, GRUB, ostree, uupd and a clock. Not the model in tests/softboot.py, on purpose."""
import contextlib, importlib.machinery, importlib.util, io, json, os, random, re, shutil, subprocess, sys, time as real, types
from pathlib import Path
W = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
os.environ["TZ"] = "UTC"; real.tzset()
DAY = 86400
REPO = "ghcr.io/mattgrass2001-bit/tgos"
ID, FB, CNT, OK = "greenboot_next_deployment_id", "fallback", "boot_counter", "boot_success"
NEWPROG = os.environ.get("NEWPROG", str(W / "new/tgos-failed-updates"))

def digest(img): return "sha256:" + img.encode().hex().ljust(64, "0")

class Mark:
    def __init__(self): self.there = False
    def exists(self): return self.there

class PowerLoss(BaseException): pass
class Broken(Exception): pass

def load(path, name):
    l = importlib.machinery.SourceFileLoader(name, str(path))
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, l)); l.exec_module(m); return m

class E:
    """An entry of the boot menu."""
    n = 0
    def __init__(s, img, etc=frozenset(), pkg=(), karg="", serial=0, tag="stable", timer=True):
        s.img, s.etc, s.pkg, s.karg, s.serial, s.tag, s.timer = img, frozenset(etc), tuple(pkg), karg, serial, tag, timer
        s.pinned = s.mine = s.locked = False
    @property
    def csum(s): return (digest(s.img)[7:39] + ("+".join(s.pkg)).encode().hex()).ljust(64, "0")[:64] if s.pkg else digest(s.img)[7:]
    @property
    def gid(s): return s.csum if s.pkg else digest(s.img)                     # greenboot's name
    def __repr__(s): return s.img + ("+" + ",".join(s.pkg) if s.pkg else "") + ("'" + s.karg if s.karg else "") + ("^" if s.pinned else "") + (f"@{s.tag}" if s.tag != "stable" else "")

MODS = {}
class World:
    def __init__(w, folder, versions, menu, progs=None):
        """versions: img -> [number, kind]; progs: img -> 'old' for 0.1.10's program."""
        w.dir = Path(folder); shutil.rmtree(w.dir, ignore_errors=True); (w.dir / "var").mkdir(parents=True); (w.dir / "run").mkdir()
        (w.dir / "source.json").write_text((W / "repo/data/update-source.json").read_text())
        w.v = {k: list(x) for k, x in versions.items()}; w.progs = progs or {}
        w.menu, w.env, w.staged, w.booted = menu, {}, None, None
        w.now, w.stamp, w.boots = 1766000000.0, 0.0, 0
        w.rolled_back, w.last_said, w.journal, w.logs, w.stops = False, ("", ""), [], [], False
        w.latest = menu[0].img; w.uupd, w.soon, w.silent = "", 0, False
        w.rpm_silent = False; w.writes_left = None; w.invocation = 0
        w.marks = {k: Mark() for k in ("OSTREE_BOOTED", "STAGED", "LOCKED")}; w.marks["OSTREE_BOOTED"].there = True
        w.trace = []; w.picked = False; w.answers = []; w.cmds = []
        for p, path in (("new", NEWPROG), ("old", W / "old/tgos-failed-updates")):
            if p not in MODS: MODS[p] = load(path, "fu_" + p)
            w.patch(MODS[p])
        w.fus = MODS
    def patch(w, m):
        m.run, m.ask, m.log = w.run, w.ask, lambda prio, msg: w.logs.append((prio, msg))
        m.STATE, m.BEFORE, m.SOURCE = w.dir / "var/failed-updates.json", w.dir / "run", w.dir / "source.json"
        m.GRUBENV, m.BOOT_ID, m.GREENBOOT_CONF = w.dir / "none/grubenv", w.dir / "boot_id", w.dir / "none/conf"
        for k, x in w.marks.items(): setattr(m, k, x)
        m.boot_writable = lambda: True
        m.time = types.SimpleNamespace(time=lambda: w.now, monotonic=lambda: w.now, sleep=w.sleep, localtime=lambda t=None: real.localtime(w.now if t is None else t),
                                       gmtime=lambda t=None: real.gmtime(w.now if t is None else t), strftime=real.strftime)
        m.syslog = types.SimpleNamespace(openlog=lambda *a: None, syslog=lambda *a: None, LOG_ERR=3)
    def sleep(w, s): w.now += s
    def note(w, *a): w.trace.append(" ".join(map(str, a)))
    def kind(w, e): return e.karg if e.karg in ("dies", "fails") else w.v[e.img][1]
    def ver(w, img): return f"45.20261207-tgos.{w.v[img][0]}"
    def prog(w, e): return MODS[w.progs.get(e.img, "new")]
    def deps(w): return ([w.staged] if w.staged else []) + w.menu
    # --- disk
    def write(w):
        if w.writes_left is not None:
            if w.writes_left <= 0: raise PowerLoss
            w.writes_left -= 1
    def set(w, **kv): w.write(); w.env.update(kv)
    def unset(w, *ns):
        w.write()
        for n in ns: w.env.pop(n, None)
    # --- commands
    def fail(w, cmd, err="error"): raise subprocess.CalledProcessError(1, cmd, "", err)
    def run(w, cmd, timeout=30):
        w.cmds.append(cmd)
        if cmd[0] == "grub2-editenv":
            if cmd[2] == "list": return "".join(f"{k}={v}\n" for k, v in w.env.items())
            if cmd[2] == "unset": w.unset(*cmd[3:])
            elif cmd[2] == "set": w.set(**dict(kv.split("=", 1) for kv in cmd[3:]))
            else: raise AssertionError(cmd)
            return ""
        if cmd[:2] == ["bootc", "status"]: return json.dumps({"status": w.bootc()})
        if cmd[:3] == ["rpm-ostree", "status", "--json"]:
            if w.rpm_silent or w.stops: w.fail(cmd, "Activation timed out")
            return json.dumps({"deployments": [w.row(d) for d in w.deps()], "transaction": None})
        if cmd[:3] == ["rpm-ostree", "cleanup", "--pending"]:
            w.write(); w.drop_staged(); at = w.menu.index(w.booted); w.menu = [d for d in w.menu[:at] if d.pinned] + w.menu[at:]; return ""
        if cmd[:3] == ["ostree", "admin", "set-default"]:
            w.write(); d = w.deps(); e = d[int(cmd[3])]
            if e is not w.staged:
                w.drop_staged(); w.menu.remove(e); w.menu.insert(0, e)
            return ""
        if cmd[:3] == ["ostree", "admin", "lock-finalization"]:
            if w.staged is None: w.fail(cmd)
            w.staged.locked = cmd[3:] != ["--unlock"]; w.marks["LOCKED"].there = w.staged.locked; return ""
        if cmd[:2] == ["ostree", "show"]:
            for d in w.deps():
                if d.pkg and "base" + digest(d.img)[7:] == cmd[3] or not d.pkg and d.csum == cmd[3]: return f"'{digest(d.img)}'\n"
            w.fail(cmd, "No such metadata key")
        if cmd[:2] == ["ostree", "rev-parse"]:
            return "base" + digest(next(d for d in w.deps() if d.csum == cmd[2][:-1]).img)[7:] + "\n"
        if cmd[0] == "journalctl":
            if "-b" in cmd: return "\n".join(w.journal) if cmd[3] == "0" else w.last_said[cmd[3] != "-1"]
            return w.uupd
        if cmd[0] == "sync": return ""
        if cmd[0] == "skopeo":
            img = w.named(cmd[-1].rsplit(":", 1)[1])
            return json.dumps({"Digest": digest(img), "Labels": {"org.opencontainers.image.version": w.ver(img)}})
        if cmd[0] == "curl": return "[]"
        if cmd[0] == "systemctl" and "start" in cmd: w.soon += 1; return ""
        raise AssertionError(cmd)
    def ask(w, cmd, timeout=10):
        if cmd[0] == "journalctl": return w.run(cmd)
        if cmd[:2] == ["systemctl", "is-system-running"]: return "stopping\n" if w.stops else "running\n"
        if cmd[:2] == ["systemctl", "is-active"]: return "inactive\n" * len(cmd[2:])
        if cmd[:2] == ["systemctl", "show"]:
            on = w.booted.timer
            says = {"uupd.timer": {"LoadState": "loaded", "UnitFileState": "enabled" if on else "disabled", "ActiveState": "active" if on else "inactive"},
                    "uupd.service": {"LoadState": "loaded", "ActiveState": "inactive", "SubState": "dead", "Result": "success", "ExecMainExitTimestamp": "x"}}.get(cmd[2], {"LoadState": "loaded", "ActiveState": "inactive"})
            return "".join(f"{p[11:]}={says.get(p[11:], '')}\n" for p in cmd if p.startswith("--property="))
        raise AssertionError(cmd)
    def named(w, tag): return w.latest if tag == "stable" else next(i for i, x in w.v.items() if x[0] == tag)
    def row(w, d):
        return {"booted": d is w.booted, "staged": d is w.staged, "checksum": d.csum, "serial": d.serial, "osname": "default", "pinned": d.pinned, "requested-packages": list(d.pkg),
                "container-image-reference": f"ostree-image-signed:docker://{REPO}:{d.tag}", "container-image-reference-digest": digest(d.img), "version": w.ver(d.img), "finalization-locked": d.locked}
    def bootc(w):
        def entry(d):
            if d is None: return None
            return {"image": None if d.pkg else {"imageDigest": digest(d.img), "version": w.ver(d.img), "image": {"image": f"{REPO}:{d.tag}", "transport": "registry"}}, "incompatible": bool(d.pkg),
                    "ostree": {"checksum": d.csum, "stateroot": "default", "deploySerial": d.serial}, "downloadOnly": d.locked}
        others = [d for d in w.menu if d is not w.booted]
        return {"staged": entry(w.staged), "booted": entry(w.booted), "rollback": entry(others[0] if others else None), "otherDeployments": [entry(d) for d in others[1:]],
                "rollbackQueued": bool(others) and w.menu.index(others[0]) < w.menu.index(w.booted)}
    def drop_staged(w): w.staged = None; w.marks["STAGED"].there = w.marks["LOCKED"].there = False
    def stage(w, e): w.staged = e; w.marks["STAGED"].there = True; w.marks["LOCKED"].there = False
    def tgos(w, *words, e=None):
        said = len(w.logs)
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(out):
            rc = w.prog(e or w.booted).main(["tgos-failed-updates", *words])
        w.out = out.getvalue()
        wrong = [m for _, m in w.logs[said:] if re.search(r"\b(NameError|UnboundLocalError|AttributeError|TypeError|IndexError|AssertionError|StopIteration|KeyError|ValueError)\(", m)]
        if wrong: raise Broken(wrong)
        return rc
    # --- a start
    def rollback(w):
        """greenboot: bootc's or rpm-ostree's own way back."""
        i = w.menu.index(w.booted)
        others = [d for d in w.menu if d is not w.booted]
        if not others: raise subprocess.CalledProcessError(1, "rollback")
        if w.booted.pkg:
            e = w.menu[i + 1] if i + 1 < len(w.menu) else w.booted
        else:
            if others[0].pkg: raise subprocess.CalledProcessError(1, "bootc rollback")
            e = w.booted if i else others[0]
        w.write(); w.drop_staged(); w.menu.remove(e); w.menu.insert(0, e)
    def grub(w):
        entry = 0
        if w.env.get(CNT, "") != "" and w.env.get(OK) == "0":
            if w.env[CNT] in ("0", "-1"): entry = 1; w.set(**{CNT: "-1"})
            else: w.set(**{CNT: str(int(w.env[CNT]) - 1)})
        w.set(**{OK: "0"}); return entry
    def start(w, choice=None):
        w.staged = None; w.drop_staged(); w.stops = False; w.journal = []; w.booted = None; w.boots += 1; w.checked = False; w.picked = choice is not None
        for f in (w.dir / "run").iterdir(): f.unlink()
        (w.dir / "boot_id").write_text(f"boot-{w.boots}\n"); w.now += 60; w.soon = 0
        entry = w.grub()
        w.by_itself = entry
        if choice is not None: entry = choice
        if entry >= len(w.menu): return "firmware"
        if w.kind(w.menu[entry]) == "noload":
            if w.env.get(FB) != "1" or entry == 1 or len(w.menu) < 2 or w.kind(w.menu[1]) == "noload": return "menu"
            entry = 1
        w.booted = w.menu[entry]
        before, w.rolled_back = w.rolled_back is True, w.rolled_back and "earlier"
        said = "INFO  greenboot            > Rollback successful"; w.last_said = said if before else "", said if w.rolled_back else ""
        if w.kind(w.booted) == "dies": return "dies"
        w.tgos("unfinalized")
        env, mine, w.rolled_back = w.env, w.booted.gid, False
        if env.get(ID) and env[ID] != mine:
            w.journal.append(f"GRUB kernel fallback detected: expected deployment {env[ID]}, booted {mine}")
            try: w.rollback(); w.unset(ID); w.unset(FB)
            except subprocess.CalledProcessError: pass
        elif before: w.journal.append("FALLBACK BOOT DETECTED! Default bootc deployment has been rolled back.")
        elif env.get(FB) == "1": w.unset(FB)
        if w.kind(w.booted) == "ok":
            w.tgos("record"); w.checked = True
            w.set(**{OK: "1"}); w.unset(CNT)
            if ID in env: w.unset(ID)
            w.tgos("arm-next"); return "healthy"
        w.set(**{OK: "0"})
        if env.get(CNT, "") == "": w.set(**{CNT: "3"}); r = "again"
        elif int(env[CNT]) > 0: r = "again"
        elif not env.get(ID): r = "stays"
        else:
            try: w.rollback(); w.rolled_back = True; w.unset(CNT); w.unset(ID); r = "back"
            except subprocess.CalledProcessError: r = "stays"
        w.tgos("rest")
        if r != "stays": w.shut_down()
        return r
    def told(w):
        try: return json.loads((w.dir / "run/update-notice.json").read_text())
        except (OSError, ValueError): return {}
    # --- updates
    def due(w):
        at = (w.now - 4 * 3600) // DAY * DAY + 4 * 3600
        return w.booted.timer and w.stamp < at
    def update(w, how="works", unit="uupd", ends_pc=False):
        """One run of uupd. how: works, offline (uupd refuses), server (the tool fails), cut (the PC shuts down after the load, before the end)."""
        w.invocation += 1; os.environ["INVOCATION_ID"] = f"{w.invocation:032x}"
        os.environ["SERVICE_RESULT"], os.environ["EXIT_STATUS"] = ("success", "0") if how == "works" else ("exit-code", "1") if how != "cut" else ("signal", "TERM")
        w.uupd = {"offline": json.dumps({"msg": "Hardware checks failed", "error": "network is not online"}), "server": json.dumps({"module": "system", "exit_code": 1, "output": "dial tcp: i/o timeout"}),
                  "works": json.dumps({"module": "system", "exit_code": 0}), "cut": "{}"}[how] + "\n"
        w.tgos("before", unit); answer = "none"
        if how != "offline":
            tool = "rpm-ostree" if w.booted.pkg or w.staged and w.staged.pkg else "bootc"; rc = 0
            if w.prog(w.booted) is MODS["new"]:
                rc = w.tgos("offered", tool); answer = rc if rc != 77 else (w.prog(w.booted).answered() or "77")
            if rc != 77 and how != "server": w.upgrade(tool)
        if how == "cut": w.stops = True
        w.tgos("after", unit)
        w.now += 300
        return answer
    def upgrade(w, tool):
        o = w.staged or w.booted if tool == "bootc" else w.deps()[0]
        img = w.named(o.tag)
        if img == o.img: return
        w.stage(E(img, pkg=o.pkg if tool != "bootc" else (), karg=w.booted.karg, tag=o.tag, timer=w.booted.timer))
        w.fix_serial(w.staged)
    def fix_serial(w, e):
        same = [d.serial for d in w.menu if d.csum == e.csum]
        e.serial = max(same) + 1 if same else 0
    def shut_down(w, by_ostree=True):
        w.stops = True
        if w.staged is not None:
            if not w.booted.pkg: w.set(**{ID: w.staged.gid, FB: "1"})             # with packages greenboot cannot ask rpm-ostree (KI-186)
            w.tgos("arm")
        w.tgos("arm-next")
        w.keep_version()
        if w.staged is not None and not w.staged.locked:
            w.write(); new = w.staged; new.etc = w.booted.etc; new.timer = w.booted.timer
            w.menu = [new] + [d for d in w.menu if d is w.booted or d.pinned]
        w.drop_staged(); w.stops = False
    def keep_version(w):
        new = w.staged
        if new is None or new.locked: return
        mine = [d for d in w.menu if d.pinned and d.mine]
        try: skip = {e["digest"] for e in json.loads((w.dir / "var/failed-updates.json").read_text())["entries"] if e.get("by") != "older"}
        except OSError: skip = set()
        num = lambda d: tuple(map(int, w.v[d.img][0].split(".")))
        good = lambda d: digest(d.img) not in skip | {digest(new.img)}
        stays = [d for d in w.menu if d is w.booted or d.pinned and not d.mine]; keep = None
        if not any(map(good, stays)):
            after = w.menu if digest(w.booted.img) in skip else w.menu[w.menu.index(w.booted) + 1:]
            keep = next((d for d in w.menu if d not in stays and good(d) and not num(d) > num(w.booted) and (d in after or num(w.booted) > num(d))), None)
        for d in mine:
            if d is not keep: d.pinned = d.mine = False
        if keep is not None: keep.pinned = keep.mine = True
    def back(w):
        fu = w.prog(w.booted)
        listed = fu.load(quiet=True); f = getattr(fu, "failed_here", lambda x: x)
        p = fu.plan(fu.status(), {e["digest"] for e in f(listed)})
        if isinstance(p, str): return None
        with contextlib.redirect_stdout(io.StringIO()):
            args = [fu.digest(p["bad"]), fu.entry_of(p["good"]) if hasattr(fu, "entry_of") else p["good"]["checksum"]]
            if hasattr(fu, "goes") and fu.goes(p): args.append(fu.goes(p))
            return fu.back_now(*args) == 0
    def page(w):
        return w.fus["new"].facts() if w.prog(w.booted) is MODS["new"] else {}
