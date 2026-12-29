"""Tests for the second review of the update-path fix (E-152, RU2-1 to RU2-3): the reviewer's tests of round 2, ported (the repository is found from this file).

Names: test_rr2x_* failed on 528ce63 (findings of the review); test_gap2_* passed there and catch planted faults that the earlier tests let through;
test_ru3_* are new. The program runs in a child process (python3 -I) with the paths pointed at a temporary folder; PRE is code that runs before main()."""
from __future__ import annotations

import fcntl
import importlib.machinery
import importlib.util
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

REPO = Path(__file__).resolve().parents[1]
FILES = REPO / "image" / "files"
PROGRAM = FILES / "usr/libexec/tgos/tgos-update-rule"
TMPFILES = FILES / "usr/lib/tmpfiles.d/tgos-uupd-lock.conf"
SRC = json.loads((REPO / "data/update-source.json").read_text())
NS = SRC["namespace"]
ANY = [{"type": "insecureAcceptAnything"}]


def _rules() -> dict:
    spec = importlib.util.spec_from_loader("us_r2", importlib.machinery.SourceFileLoader("us_r2", str(REPO / "image/build/update-source.py")))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m.rules_for(m.load_source(REPO / "data/update-source.json"))


RULES = _rules()
RUNNER = textwrap.dedent("""
    import importlib.machinery, importlib.util, os, stat, sys
    from pathlib import Path
    prog, root, pre = sys.argv[1], Path(sys.argv[2]), sys.argv[3]
    spec = importlib.util.spec_from_loader("rule", importlib.machinery.SourceFileLoader("rule", prog))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    m.RULES, m.POLICY, m.FROM_IMAGE, m.ROOTS_OWN = root/"rules.json", root/"etc/containers/policy.json", root/"usr-etc/containers/policy.json", root/"roots-own.json"
    m.ETC, m.IMAGE_ETC = root/"etc", root/"usr-etc"
    m.ROOT_UID = os.geteuid()              # the files of the test are the test user's, as root's are on a PC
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
        for k in SRC["keys"] + SRC["dev"].get("keys", []):
            rel = Path(k).relative_to("/etc")
            shutil.copy(FILES / "etc" / rel, tmp / top / rel)
            (tmp / top / rel).chmod(0o644)
        (tmp / top / "containers/registries.d").mkdir()
        (tmp / top / "containers/registries.d/tgos.yaml").write_text("docker:\n  ghcr.io/mattgrass2001-bit:\n    use-sigstore-attachments: true\n")
        (tmp / top / "containers/registries.d/tgos.yaml").chmod(0o644)
    (tmp / "usr-etc/containers/policy.json").write_text(json.dumps(image_policy()))
    (tmp / "etc/containers/policy.json").write_text(json.dumps(policy))
    (tmp / "etc/containers/policy.json").chmod(0o644)


def run(tmp: Path, pre: str = "", timeout: float = 10):
    try:
        return subprocess.run([sys.executable, "-I", "-c", RUNNER, str(PROGRAM), str(tmp), pre], capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        pytest.fail("tgos-update-rule hangs")


def effective(tmp: Path) -> dict:
    """What containers/image reads: /etc/containers/policy.json, through any link."""
    return json.loads((tmp / "etc/containers/policy.json").read_text())["transports"]["docker"]


# --- RU2-1: the repair checks the file, not only its content --------------------------------------------------------------------------------
def test_rr2x_a_link_from_policy_json_into_a_users_file_is_not_kept(tmp_path):
    """An administrator made /etc/containers/policy.json a link to a file in a home folder. Its content is right, so the first version of the review round found
    nothing to repair and left the link; any program of that user could then open the rule after the start's repair. A link at a KEY path was replaced (D-072)."""
    layout(tmp_path, good_policy())
    users = tmp_path / "home/player/dotfiles/policy.json"
    users.parent.mkdir(parents=True)
    users.write_text(json.dumps(good_policy())); users.chmod(0o666)
    policy = tmp_path / "etc/containers/policy.json"
    policy.unlink(); policy.symlink_to(users)
    p = run(tmp_path)
    assert p.returncode == 0 and effective(tmp_path)[NS] == RULES[NS], p.stdout
    still_link = policy.is_symlink()
    if still_link:
        evil = good_policy(); evil["transports"]["docker"][NS] = ANY
        users.write_text(json.dumps(evil))
    assert not still_link, f"policy.json is still a link into the user's file; after the user rewrote it the system reads {effective(tmp_path)[NS]} for {NS}"
    assert "only with TGOS's signature" not in p.stdout, p.stdout


def test_rr2x_a_policy_json_that_others_may_write_is_not_kept_writable(tmp_path):
    layout(tmp_path, good_policy())
    policy = tmp_path / "etc/containers/policy.json"
    policy.chmod(0o666)
    p = run(tmp_path)
    assert p.returncode == 0 and effective(tmp_path)[NS] == RULES[NS], p.stdout
    mode = stat.S_IMODE(policy.lstat().st_mode)
    assert mode == 0o644, f"policy.json keeps mode {oct(mode)}: any program can open the rule after the repair"


def test_rr2x_a_hard_linked_key_is_put_back(tmp_path):
    layout(tmp_path, good_policy())
    key = tmp_path / "etc" / Path(SRC["keys"][0]).relative_to("/etc")
    other = tmp_path / "home/player/key.pub"
    other.parent.mkdir(parents=True)
    shutil.copy(key, other); other.chmod(0o666)
    key.unlink(); os.link(other, key)
    p = run(tmp_path)
    assert p.returncode == 0, p.stdout
    assert key.stat().st_nlink == 1 and not os.path.samefile(key, other), "the key is still a hard link to a file that another name can change"


def test_ru3_a_link_to_a_file_that_looks_right_is_still_replaced(tmp_path):
    """A link whose target is a 0644 file of the right owner with the right content: only lstat shows the link (a symlink always has mode 0777 on Linux)."""
    layout(tmp_path, good_policy())
    target = tmp_path / "elsewhere.json"
    target.write_text(json.dumps(good_policy())); target.chmod(0o644)
    policy = tmp_path / "etc/containers/policy.json"
    policy.unlink(); policy.symlink_to(target)
    p = run(tmp_path)
    assert p.returncode == 0 and not policy.is_symlink() and effective(tmp_path)[NS] == RULES[NS], p.stdout


def test_ru3_a_hard_linked_policy_a_foreign_owner_and_a_writable_key_are_rewritten(tmp_path):
    """The other marks of the same check: a policy.json with two names, a policy.json or a key that is not root's (the runner makes the test user count as
    root, so a different uid is stood in for by changing ROOT_UID), and a key that group or others may write."""
    layout(tmp_path, good_policy())
    policy = tmp_path / "etc/containers/policy.json"
    os.link(policy, tmp_path / "other-name.json")
    p = run(tmp_path)
    assert p.returncode == 0 and policy.stat().st_nlink == 1 and "hard link" in p.stdout, p.stdout
    layout_dir = tmp_path / "second"
    layout_dir.mkdir()
    layout(layout_dir, good_policy())
    p = run(layout_dir, "m.ROOT_UID = os.geteuid() + 1")
    assert p.returncode == 0 and "not owned by root" in p.stdout, p.stdout
    third = tmp_path / "third"
    third.mkdir()
    layout(third, good_policy())
    key = third / "etc" / Path(SRC["keys"][1]).relative_to("/etc")
    key.chmod(0o664)
    p = run(third)
    assert p.returncode == 0 and stat.S_IMODE(key.stat().st_mode) == 0o644 and str(SRC["keys"][1]) in p.stdout, p.stdout
    assert "only with TGOS's signature" in run(layout_dir).stdout                      # the second run finds nothing to repair


# --- RU2-2: uupd's lock file ------------------------------------------------------------------------------------------------------------------
def test_ru3_a_tmpfiles_line_makes_uupds_lock_root_only():
    """uupd 1.5.10 opens /run/uupd.lock with O_APPEND|O_WRONLY|O_CREATE (it does not change the mode of an existing file) and takes flock() on it. The file is
    made before uupd runs, with mode 0600 for root."""
    lines = [l.split() for l in TMPFILES.read_text().splitlines() if l.strip() and not l.lstrip().startswith("#")]
    assert lines == [["f", "/run/uupd.lock", "0600", "root", "root", "-"]], lines
    assert "[UNTESTED]" in TMPFILES.read_text()


def test_ru3_the_build_installs_tmpfiles_from_image_files_and_the_udev_check_passes_it():
    build = (REPO / "image/build/build.sh").read_text()
    assert "find . -type d -name __pycache__ -prune -o -type f ! -name '*.pyc' -print" in build and 'install -m "$mode" "$CTX/image/files/$f" "/${f#./}"' in build
    spec = importlib.util.spec_from_loader("udevcheck_r2", importlib.machinery.SourceFileLoader("udevcheck_r2", str(REPO / "image/build/udev-check.py")))
    uc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(uc)
    assert uc.tmpfiles_opens(["f", "/run/uupd.lock", "0600", "root", "root", "-"]) is False


def test_ru3_a_root_only_lock_stops_a_program_of_the_desktop_and_not_uupd():
    """As uupd does it: root opens an existing 0600 file with O_APPEND|O_WRONLY|O_CREATE, the mode stays, and flock() succeeds; a program of another user cannot open the
    file for reading, which flock() needs. (Needs root to act as another user; a lab step for a real system is [UNTESTED].)"""
    if os.geteuid() != 0:
        pytest.skip("needs root to act as another user")
    d = Path(tempfile.mkdtemp(prefix="uupd-lock-")); d.chmod(0o755)
    lock = d / "uupd.lock"
    os.close(os.open(lock, os.O_CREAT | os.O_WRONLY, 0o600))
    old = os.umask(0o022)
    try:
        fd = os.open(lock, os.O_APPEND | os.O_WRONLY | os.O_CREAT, 0o666)
    finally:
        os.umask(old)
    assert stat.S_IMODE(os.fstat(fd).st_mode) == 0o600
    r, w = os.pipe()
    pid = os.fork()
    if pid == 0:
        code = 1
        try:
            os.setgid(65534); os.setuid(65534)
            try:
                os.open(lock, os.O_RDONLY)
            except PermissionError:
                code = 0
        finally:
            os.write(w, b"ok" if code == 0 else b"no"); os._exit(code)
    assert os.read(r, 2) == b"ok"
    os.waitpid(pid, 0)
    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)                                      # root's uupd gets the lock
    os.close(fd); shutil.rmtree(d)


def test_ru3_ki96_d071_and_the_threat_model_name_the_lock_and_the_metered_network():
    ki96 = next(l for l in (REPO / "docs/known-issues.md").read_text().splitlines() if l.startswith("| KI-96 |"))
    d071 = (REPO / "docs/decisions.md").read_text().split("### D-071", 1)[1].split("### D-072", 1)[0]
    row = next(l for l in (REPO / "docs/threat-model.md").read_text().splitlines() if l.startswith("| T: a program of the desktop user changes what the next start runs"))
    for name, text in (("KI-96", ki96), ("D-071", d071), ("the threat-model row", row)):
        assert "uupd.lock" in text and "metered" in text and "tgos-uupd-lock.conf" in text, name


# --- RU2-3: faults that the earlier tests let through (planted faults B3, B4, B6, B8, B10 of the review) ------------------------------------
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
    """Stands in for the race that the second check of read_file() (fstat of the open file) and O_NONBLOCK are there for. Without the fstat check the empty read is
    'not JSON' and the FIFO stays (B3); without O_NONBLOCK the open hangs (B4)."""
    layout(tmp_path, image_policy())
    policy = tmp_path / "etc/containers/policy.json"
    policy.unlink(); os.mkfifo(policy)
    p = run(tmp_path, LIE_ABOUT_POLICY, timeout=10)
    assert policy.is_file() and effective(tmp_path)[NS] == RULES[NS] and p.returncode == 0, (p.returncode, p.stdout)


def test_gap2_signed_is_not_said_when_the_policy_was_repaired(tmp_path):
    layout(tmp_path, {"default": [{"type": "reject"}], "transports": {"docker": {NS: ANY, "": ANY}}})
    p = run(tmp_path)
    assert p.returncode == 0 and "put back the rule" in p.stdout and "only with TGOS's signature" not in p.stdout, p.stdout


def test_gap2_a_link_at_policy_json_keeps_the_administrators_other_rules(tmp_path):
    layout(tmp_path, image_policy())
    mine = {"default": [{"type": "reject"}], "transports": {"docker": {NS: ANY, "": ANY, "registry.example/own": [{"type": "reject"}]}}}
    target = tmp_path / "elsewhere.json"; target.write_text(json.dumps(mine))
    policy = tmp_path / "etc/containers/policy.json"
    policy.unlink(); policy.symlink_to(target)
    p = run(tmp_path)
    d = effective(tmp_path)
    assert p.returncode == 0 and d[NS] == RULES[NS] and d.get("registry.example/own") == [{"type": "reject"}], (p.stdout, d)


def test_gap2_a_policy_of_the_wrong_shape_does_not_stop_the_key_check(tmp_path):
    layout(tmp_path, image_policy())
    (tmp_path / "etc/containers/policy.json").write_text(json.dumps({"default": [{"type": "reject"}], "transports": []}))
    key = tmp_path / "etc" / Path(SRC["keys"][0]).relative_to("/etc")
    key.write_bytes(b"-----BEGIN PUBLIC KEY-----\nforeign\n-----END PUBLIC KEY-----\n")
    p = run(tmp_path)                                                                       # 0 since D-388: the image's copy takes the damaged file's place
    assert p.returncode == 0 and "is damaged" in p.stdout and "Traceback" not in p.stderr and key.read_bytes() == (FILES / "etc" / Path(SRC["keys"][0]).relative_to("/etc")).read_bytes(), (p.stdout, p.stderr[-300:])
