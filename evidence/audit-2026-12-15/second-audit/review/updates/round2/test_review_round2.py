"""Independent review, round 2, of local/fix-updates (528ce63). Run from the worktree's root:

    PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider review/updates/round2/test_review_round2.py

TGOS_REPO may point at another checkout (a copy with a planted fault). Tests named test_rr2x_* FAIL on 528ce63 (findings);
tests named test_gap2_* PASS on 528ce63 and fail on a planted fault that 528ce63's own tests let through (mutants2.py)."""
from __future__ import annotations

import fcntl
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import textwrap
import time
from pathlib import Path

import pytest

REPO = Path(os.environ.get("TGOS_REPO", "."))
FILES = REPO / "image" / "files"
PROGRAM = FILES / "usr/libexec/tgos/tgos-update-rule"
SRC = json.loads((REPO / "data/update-source.json").read_text())
NS = SRC["namespace"]
ANY = [{"type": "insecureAcceptAnything"}]


def rules() -> dict:
    import importlib.machinery, importlib.util
    spec = importlib.util.spec_from_loader("us2", importlib.machinery.SourceFileLoader("us2", str(REPO / "image/build/update-source.py")))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m.rules_for(m.load_source(REPO / "data/update-source.json"))


RULES = rules()
# PRE is python code run before main(): it may patch os functions to stand in for a race.
RUNNER = textwrap.dedent("""
    import importlib.machinery, importlib.util, os, stat, sys
    from pathlib import Path
    prog, root, pre = sys.argv[1], Path(sys.argv[2]), sys.argv[3]
    spec = importlib.util.spec_from_loader("rule", importlib.machinery.SourceFileLoader("rule", prog))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    m.RULES, m.POLICY, m.FROM_IMAGE, m.ROOTS_OWN = root/"rules.json", root/"etc/containers/policy.json", root/"usr-etc/containers/policy.json", root/"roots-own.json"
    m.ETC, m.IMAGE_ETC = root/"etc", root/"usr-etc"
    exec(pre)
    sys.exit(m.main())
""")


def image_policy() -> dict:
    return {"default": [{"type": "reject"}], "transports": {"docker": {"": ANY}}}


def good_policy() -> dict:
    p = image_policy()
    p["transports"]["docker"].update(RULES)
    return p


def layout(tmp: Path, policy: dict) -> None:
    (tmp / "rules.json").write_text(json.dumps(RULES))
    for top in ("etc", "usr-etc"):
        (tmp / top / "containers").mkdir(parents=True)
        (tmp / top / "pki/containers").mkdir(parents=True)
        for k in SRC["keys"]:
            rel = Path(k).relative_to("/etc")
            shutil.copy(FILES / "etc" / rel, tmp / top / rel)
    (tmp / "usr-etc/containers/policy.json").write_text(json.dumps(image_policy()))
    (tmp / "etc/containers/policy.json").write_text(json.dumps(policy))


def run(tmp: Path, pre: str = "", timeout: float = 10):
    try:
        return subprocess.run([sys.executable, "-I", "-c", RUNNER, str(PROGRAM), str(tmp), pre], capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        pytest.fail("tgos-update-rule hangs")


def effective(tmp: Path) -> dict:
    """What containers/image reads: /etc/containers/policy.json, through any link."""
    return json.loads((tmp / "etc/containers/policy.json").read_text())["transports"]["docker"]


# --- RU2-1: the repair checks only the content; a policy.json or a key that a desktop program can still write is kept ---------------------
def test_rr2x_a_link_from_policy_json_into_a_users_file_is_not_kept(tmp_path):
    """An administrator once made /etc/containers/policy.json a link to a file in a home folder (a dotfiles manager does this). Its content
    is right, so 528ce63 reads it through the link, finds nothing to repair and writes nothing: the link stays. Any program of that user can
    then open the rule for TGOS's namespace after the start's repair, and root's next update (uupd at 04:00) reads it. 528ce63 replaces a
    link at a KEY path for this reason (D-072), but not at policy.json."""
    layout(tmp_path, good_policy())
    users = tmp_path / "home/player/dotfiles/policy.json"
    users.parent.mkdir(parents=True)
    users.write_text(json.dumps(good_policy())); users.chmod(0o666)
    policy = tmp_path / "etc/containers/policy.json"
    policy.unlink(); policy.symlink_to(users)
    p = run(tmp_path)
    assert p.returncode == 0 and effective(tmp_path)[NS] == RULES[NS], p.stdout      # premise: the repair ran and found the rule
    still_link = policy.is_symlink()
    if still_link:                                                                   # what the user's program can do afterwards
        evil = good_policy(); evil["transports"]["docker"][NS] = ANY
        users.write_text(json.dumps(evil))
    assert not still_link, f"policy.json is still a link into the user's file; after the user rewrote it the system reads {effective(tmp_path)[NS]} for {NS}"


def test_rr2x_a_policy_json_that_others_may_write_is_not_kept_writable(tmp_path):
    """The same with a regular file of mode 0666 (or a user as owner): right content, so nothing is written and the mode stays."""
    layout(tmp_path, good_policy())
    policy = tmp_path / "etc/containers/policy.json"
    policy.chmod(0o666)
    p = run(tmp_path)
    assert p.returncode == 0 and effective(tmp_path)[NS] == RULES[NS], p.stdout
    mode = stat.S_IMODE(policy.lstat().st_mode)
    assert mode & 0o022 == 0, f"policy.json keeps mode {oct(mode)}: any program can open the rule after the repair"


def test_rr2x_a_hard_linked_key_is_put_back(tmp_path):
    """A key file that is a hard link to a file elsewhere on the same file system (/etc and /var are one file system on ostree) with the
    image's bytes passes the compare; whoever can write the other name can change the trusted key after the start's repair."""
    layout(tmp_path, good_policy())
    key = tmp_path / "etc" / Path(SRC["keys"][0]).relative_to("/etc")
    other = tmp_path / "home/player/key.pub"
    other.parent.mkdir(parents=True)
    shutil.copy(key, other); other.chmod(0o666)
    key.unlink(); os.link(other, key)
    p = run(tmp_path)
    assert p.returncode == 0, p.stdout
    assert key.stat().st_nlink == 1 and not os.path.samefile(key, other), "the key is still a hard link to a file that another name can change"


# --- RU2-2: the residual of KI-96 leaves out uupd's lock file --------------------------------------------------------------------------------
def test_rr2x_ki96_names_uupds_lock_file_as_a_residual():
    """uupd 1.5.10 (pkg/filelock): /run/uupd.lock, created by the first run with mode 0666 & ~umask (0644 under systemd's default UMask),
    never removed; every run takes flock(LOCK_EX|LOCK_NB) 5 times a second apart and otherwise logs "An update is already in progress"
    and returns nil (exit 0, no notification). flock needs only read access, so after the first run of a start any program can hold the
    lock and make every later run - the daily one and the updater app's "Start update" (uupd-manual, --hw-check=false) - end at once.
    The premise is shown here with a non-root process; the record (KI-96, D-071) names only the load, memory and network checks."""
    if os.geteuid() == 0:
        d = Path(tempfile.mkdtemp(prefix="uupd-lock-")); d.chmod(0o755)
        lock = d / "uupd.lock"
        old = os.umask(0o022)
        try:
            fd = os.open(lock, os.O_APPEND | os.O_WRONLY | os.O_CREAT, 0o666)            # as uupd's OpenLockfile does, as root
        finally:
            os.umask(old)
        assert stat.S_IMODE(os.fstat(fd).st_mode) == 0o644
        r, w = os.pipe()
        pid = os.fork()
        if pid == 0:                                                                     # a program of the desktop user (uid 65534 here)
            try:
                os.setgid(65534); os.setuid(65534)
                h = os.open(lock, os.O_RDONLY)
                fcntl.flock(h, fcntl.LOCK_EX)
                os.write(w, b"1"); time.sleep(8)
            finally:
                os._exit(0)
        assert os.read(r, 1) == b"1"
        got = False
        for _ in range(5):                                                               # uupd's AcquireLock(Tries: 5)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB); got = True; break
            except BlockingIOError:
                time.sleep(0.2)
        os.kill(pid, 9); os.waitpid(pid, 0)
        assert not got, "premise: root's uupd would get the lock"
    ki96 = next(l for l in (REPO / "docs/known-issues.md").read_text().splitlines() if l.startswith("| KI-96 |"))
    assert "uupd.lock" in ki96, "KI-96 names only uupd's hardware checks as the residual"


# --- RU-3 again: faults that 528ce63's tests let through (mutants2.py B3, B4, B6, B8, B10) ---------------------------------------------------
LIE_ABOUT_POLICY = textwrap.dedent("""
    real_stat = os.stat
    def fake_stat(p, *a, **k):
        st = real_stat(p, *a, **k)
        if str(p) == str(m.POLICY):                                  # the check sees a small regular file; a FIFO is there when it is opened
            return os.stat_result((stat.S_IFREG | 0o644, st.st_ino, st.st_dev, 1, 0, 0, 100, 0, 0, 0))
        return st
    os.stat = fake_stat
""")


def test_gap2_a_policy_swapped_for_a_fifo_after_the_type_check_is_still_replaced(tmp_path):
    """Stands in for the race that read_file()'s second check (fstat of the open file) and O_NONBLOCK are there for: the first check is
    made to see a regular file, and a FIFO is opened. 528ce63 replaces it with the image's copy and TGOS's rule. Without the fstat check
    the empty read is 'not JSON' and the FIFO stays (B3); without O_NONBLOCK the open hangs (B4)."""
    layout(tmp_path, image_policy())
    policy = tmp_path / "etc/containers/policy.json"
    policy.unlink(); os.mkfifo(policy)
    p = run(tmp_path, LIE_ABOUT_POLICY, timeout=10)
    assert policy.is_file() and effective(tmp_path)[NS] == RULES[NS] and p.returncode == 0, (p.returncode, p.stdout)


def test_gap2_signed_is_not_said_when_the_policy_was_repaired(tmp_path):
    """D-072 and the first round: "signed" only if nothing was put back. No test of 528ce63 looks at the journal after a policy repair (B6)."""
    layout(tmp_path, {"default": [{"type": "reject"}], "transports": {"docker": {NS: ANY, "": ANY}}})
    p = run(tmp_path)
    assert p.returncode == 0 and "put back the rule" in p.stdout and "only with TGOS's signature" not in p.stdout, p.stdout


def test_gap2_a_link_at_policy_json_keeps_the_administrators_other_rules(tmp_path):
    """The author's link test only checks TGOS's rule. Reading the policy without following the link (B8) would replace it by the
    image's copy and drop the administrator's own rules (a registry of their own, which the guide supports)."""
    layout(tmp_path, image_policy())
    mine = {"default": [{"type": "reject"}], "transports": {"docker": {NS: ANY, "": ANY, "registry.example/own": [{"type": "reject"}]}}}
    target = tmp_path / "elsewhere.json"; target.write_text(json.dumps(mine))
    policy = tmp_path / "etc/containers/policy.json"
    policy.unlink(); policy.symlink_to(target)
    p = run(tmp_path)
    d = effective(tmp_path)
    assert p.returncode == 0 and d[NS] == RULES[NS] and d.get("registry.example/own") == [{"type": "reject"}], (p.stdout, d)


def test_gap2_a_policy_of_the_wrong_shape_does_not_stop_the_key_check(tmp_path):
    """A policy whose transports is a list: 528ce63 names it (<3>) and still puts back a foreign key. Without AttributeError in the catch
    the program dies with a traceback before the keys (B10)."""
    layout(tmp_path, image_policy())
    (tmp_path / "etc/containers/policy.json").write_text(json.dumps({"default": [{"type": "reject"}], "transports": []}))
    key = tmp_path / "etc" / Path(SRC["keys"][0]).relative_to("/etc")
    key.write_bytes(b"-----BEGIN PUBLIC KEY-----\nforeign\n-----END PUBLIC KEY-----\n")
    p = run(tmp_path)
    assert p.returncode == 1 and "Traceback" not in p.stderr and key.read_bytes() == (FILES / "etc" / Path(SRC["keys"][0]).relative_to("/etc")).read_bytes(), (p.stdout, p.stderr[-300:])
