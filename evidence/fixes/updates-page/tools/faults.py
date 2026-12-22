"""Faults put into the new code, one at a time; each must make a test fail. faults.py REPO PYTHON"""
import concurrent.futures as cf, os, shutil, subprocess, sys, tempfile
repo, py = sys.argv[1], sys.argv[2]
APP, UPD, NOT, FU, POL, MAIN = ("src/tgos/dashboard/app.py", "src/tgos/dashboard/updates.py", "src/tgos/dashboard/notice.py",
    "image/files/usr/libexec/tgos/tgos-failed-updates", "image/files/usr/share/polkit-1/actions/org.tgos.updates.policy", "src/tgos/dashboard/__main__.py")
F = [
 (APP, 'self.ask(heading, body, yes, go)', 'go()'),
 (APP, 'then() if response == "yes" else None', 'then()'),
 (APP, 'd.add_response("yes", yes)\n        d.set_default_response("cancel")', 'd.add_response("yes", yes)\n        d.set_default_response("yes")'),
 (APP, 'd.set_close_response("cancel")\n        d.connect("response", lambda _d, response', 'd.set_close_response("yes")\n        d.connect("response", lambda _d, response'),
 (APP, 'self.ask("Restart the PC?", f"{self.updates.restart} The PC restarts right away: save your work first.", "Restart now",\n                     self._restart)', 'self._restart()'),
 (APP, 'lambda *_: self.on_back()', 'lambda *_: self.on_restart()'),
 (APP, 'if u.back_restart else f"Keep TGOS {u.keep}..."', 'if not u.back_restart else f"Keep TGOS {u.keep}..."'),
 (APP, 'elif u.back_restart:\n                    self.ask', 'elif not u.back_restart:\n                    self.ask'),
 (APP, 'if not out.ok:\n                    self.alert("Nothing was changed"', 'if False:\n                    self.alert("Nothing was changed"'),
 (APP, 'self.set_busy(False)\n                self.read_updates()', 'self.set_busy(False)'),
 (APP, '        self.reload()\n        self.read_updates()\n', '        self.reload()\n'),
 (APP, '            self.updates_reading = False\n            if', '            if'),
 (APP, 'if new != self.updates: ', 'if False: '),
 (APP, 'if new != self.updates: ', 'if True: '),
 (APP, 'self.stack.set_hhomogeneous(False)', 'pass'),
 (APP, 'self.stack.set_vhomogeneous(False)', 'pass'),
 (APP, 'self.show_page(getattr(args, "page", None))', 'pass'),
 (APP, 'app.activate_action("page"', '("page"'),
 (APP, 'if a.status_file or getattr(a, "testing_env_run_dir", False):\n            self.updates', 'if False:\n            self.updates'),
 (APP, 'self.updates_again = True ', 'pass '),
 (APP, 'if new.updating and not self.updates_timer:', 'if False:'),
 (APP, '            self.updates_timer = 0\n            self.read_updates()', '            self.read_updates()'),
 (APP, 'if self.dialog_open():\n            return\n        modern', 'modern'),
 (APP, 'if self.busy:\n                self.alert("Not now", upd.BUSY)\n                return', 'if self.busy:\n                return'),
 (APP, 'if self.busy:\n            self.alert("Not now", upd.BUSY)\n            return', 'if self.busy:\n            return'),
 (APP, 'and not self.win.dialog_open() ', ' '),
 (APP, '            self.read_updates()                    # a click', '            pass  # a click'),
 (APP, '            return\n        self.read_updates()\n        if self.args.status_file', '            return\n        if self.args.status_file'),
 (APP, 'if u.restart:\n            parts.append(restart_button())', 'if u.ready or u.next_start:\n            parts.append(restart_button())'),
 (APP, 'b.set_sensitive(not self.busy)\n            b.connect("clicked", lambda *_: self.on_back())', 'b.connect("clicked", lambda *_: self.on_back())'),
 (APP, 'self.run_command(upd.RESTART_COMMAND, done)', 'self.run_command(upd.STATUS_COMMAND, done)'),
 (UPD, '(ostree:1)', '(ostree:0)'),
 (UPD, 'updating=doc.get("updating") is True)', 'updating=False)'),
 (UPD, '"" if doc.get("updating") is False else', '"" if not doc.get("updating") else'),
 (UPD, 'if v.updating or (v.keep and not v.back_restart):', 'if v.updating:'),
 (UPD, 'if v.updating or (v.keep and not v.back_restart):', 'if v.keep and not v.back_restart:'),
 (UPD, 'if back.get("failed") is True and not v.back_restart:', 'if back.get("failed") is True:'),
 (UPD, 'if back.get("failed") is True and not v.back_restart:', 'if False:'),
 (UPD, 'if back.get("done") is True:', 'if False:'),
 (UPD, 'if back.get("possible") is not True:', 'if not back.get("possible"):'),
 (UPD, 'f" {SOON.format(keep=keep)}" if v.back_restart else ""', '""'),
 (UPD, 'if what else "This version starts again then, with the change that is loaded."', 'if what else ""'),
 (UPD, 'if text.startswith(ON_HOLD):', 'if False:'),
 (UPD, 'DIGEST.fullmatch(digest) and', 'DIGEST.match(digest) and'),
 (UPD, 'CHECKSUM.fullmatch(checksum)):\n        v.back_text', 'CHECKSUM.match(checksum)):\n        v.back_text'),
 (UPD, 'if res.returncode == 0:\n        return Outcome(True, f"TGOS', 'if True:\n        return Outcome(True, f"TGOS'),
 (NOT, '[exe, "--page", page]', '[exe]'),
 (NOT, 'on_open or (lambda: open_dashboard(notice.page))', 'on_open or open_dashboard'),
 (NOT, 'if kind == "updated":', 'if False:'),
 (FU, 'if now is None or not digest(now) or now is not next_start(deps):', 'if now is None or not digest(now):'),
 (FU, 'last = failed_one(deps)\n    except FileNotFoundError', 'pass\n    except FileNotFoundError'),
 (FU, 'except FileNotFoundError:\n        last = failed_one(deps)', 'except FileNotFoundError:\n        last = None'),
 (FU, 'the desktop is not told of a new version")\n            return None', 'the desktop is not told of a new version")'),
 (FU, 'if kind == "none" and older is not None:', 'if older is not None:'),
 (FU, 'after_ > before_ else None', 'after_ != before_ else None'),
 (FU, 'by = None if p["moves"] else next(', 'by = next('),
 (FU, '"failed": by not in (None, "user")', '"failed": False'),
 (FU, 'if p is RUNS and out["updating"] is None:', 'if False:'),
 (FU, 'if p is RUNS and out["updating"] is None:', 'if p is RUNS and busy is None:'),
 (FU, 'return 1 if f["error"] else 0', 'return 0'),
 (FU, 'print(json.dumps(f))', 'print(f)'),
 (FU, 'state = "damaged"\n    except FileNotFoundError', 'state = "read"\n    except FileNotFoundError'),
 (FU, 'except OSError:\n        entries, state = [], "unreadable"', 'except OSError:\n        entries, state = [], "read"'),
 (POL, 'exec.argv1">back-now', 'exec.argv1">back'),
 (POL, '<allow_active>auth_admin<', '<allow_active>yes<'),
 (MAIN, 'choices=("overview", "checks", "games", "updates", "attestation"), help="open', 'choices=("overview", "checks", "games", "attestation"), help="open'),
]
T = ["tests/test_dashboard_window.py", "tests/test_dashboard_updates.py", "tests/test_login_notice.py", "tests/test_failed_updates.py"]
WHERE = {APP: T[:2], UPD: T[:2], NOT: T[2:3], FU: T[3:] + T[1:2], POL: T[1:2], MAIN: T[:3]}
def one(i):
    path, a, b = F[i]
    d = tempfile.mkdtemp(prefix="fault.")
    try:
        for x in ("src", "tests", "image", "data", "docs", "packaging", "evidence", "lab", ".github", "DEVELOPMENT.md", "CLAUDE.md", "README.md"):
            os.makedirs(os.path.dirname(f"{d}/{x}"), exist_ok=True)
            (shutil.copytree if x in ("src", "image", "data") else os.symlink)(f"{repo}/{x}", f"{d}/{x}")
        os.unlink(f"{d}/tests"); os.mkdir(f"{d}/tests")
        for f in os.listdir(f"{repo}/tests"):
            if f in ("fixtures", "conftest.py") : os.symlink(f"{repo}/tests/{f}", f"{d}/tests/{f}")
        for t in WHERE[path]: shutil.copy(f"{repo}/{t}", f"{d}/{t}")
        s = open(f"{d}/{path}").read()
        if s.count(a) != 1: return i, f"NOT APPLIED ({s.count(a)})"
        open(f"{d}/{path}", "w").write(s.replace(a, b))
        r = subprocess.run([py, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *WHERE[path]], cwd=d, env=dict(os.environ, PYTHONPATH="src"), capture_output=True, text=True, timeout=100)
        return i, {0: "SURVIVED", 1: "caught"}.get(r.returncode if i < N or r.returncode == 0 else 9, f"rc {r.returncode}: {r.stdout[-200:]}")
    finally: shutil.rmtree(d, ignore_errors=True)
whole = [(p, "\n", "\n") for p in WHERE]           # the same without a fault: every test must pass there
for p, a, _ in whole:
    first = open(f"{repo}/{p}").read().split("\n", 1)[0] + "\n"
    F.append((p, first, first))
N = len(F) - len(whole)
with cf.ThreadPoolExecutor(4) as ex: res = dict(ex.map(one, range(len(F))))
assert all(res[i] == "SURVIVED" for i in range(N, len(F))), {F[i][0]: res[i] for i in range(N, len(F))}
F = F[:N]
res = {i: res[i] for i in range(N)}
print("without a fault: all tests pass, for each of the", len(whole), "files")
for i, (p, a, b) in enumerate(F): print(f"{res[i]:9} {p.rsplit('/',1)[-1]}: {a[:70]!r} -> {b[:50]!r}")
print(sum(v == "caught" for v in res.values()), "of", len(F), "caught")
