"""The independent review of the update-path fixes (E-152, branch local/fix-updates at b8e9f8d): RU-1, RU-2 and RU-3.

The reviewer's files are kept in evidence/audit-2026-12-15/second-audit/review/updates/; the answers are in the "Review" section of
evidence/audit-2026-12-15/second-audit/fixes/updates.md. The tests named test_rr* and test_gap_* are the reviewer's, ported (the
repository is found from this file, not from the working folder); the others were added for this round. Each fails on b8e9f8d, except
the controls (a docstring that starts with "Control") and the test_gap_* tests, which pass on b8e9f8d too: they catch planted faults
that the tests of E-152 missed (evidence/audit-2026-12-15/second-audit/fixes/updates-mutants-round2.txt).
"""
from __future__ import annotations

import importlib.machinery
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
FILES = REPO / "image" / "files"
PROGRAM = FILES / "usr/libexec/tgos/tgos-update-rule"
UNIT = FILES / "usr/lib/systemd/system/tgos-update-rule.service"
SRC = json.loads((REPO / "data/update-source.json").read_text())
NS = SRC["namespace"]
ANY = [{"type": "insecureAcceptAnything"}]
P = "org.projectatomic.rpmostree1."


def module(name: str, path: Path):
    spec = importlib.util.spec_from_loader(name, importlib.machinery.SourceFileLoader(name, str(path)))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


us = module("review_update_source", REPO / "image/build/update-source.py")
RULES = us.rules_for(us.load_source(REPO / "data/update-source.json"))

# The program runs in a child process (python3 -I), so that a hang can be stopped by a timeout; the paths are pointed at TMP.
RUNNER = textwrap.dedent("""
    import importlib.machinery, importlib.util, os, sys
    from pathlib import Path
    prog, root = sys.argv[1], Path(sys.argv[2])
    spec = importlib.util.spec_from_loader("rule", importlib.machinery.SourceFileLoader("rule", prog))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    m.RULES, m.POLICY, m.FROM_IMAGE, m.ROOTS_OWN = root/"rules.json", root/"etc/containers/policy.json", root/"usr-etc/containers/policy.json", root/"roots-own.json"
    m.ETC, m.IMAGE_ETC = root/"etc", root/"usr-etc"
    m.ROOT_UID = os.geteuid()              # the files of the test are the test user's, as root's are on a PC
    sys.exit(m.main())
""")


def layout(tmp: Path, policy: dict) -> None:
    (tmp / "rules.json").write_text(json.dumps(RULES))
    for top in ("etc", "usr-etc"):
        (tmp / top / "containers").mkdir(parents=True)
        (tmp / top / "pki/containers").mkdir(parents=True)
        for k in SRC["keys"] + SRC["dev"].get("keys", []):
            rel = Path(k).relative_to("/etc")
            shutil.copy(FILES / "etc" / rel, tmp / top / rel)
        (tmp / top / "containers/registries.d").mkdir()
        (tmp / top / "containers/registries.d/tgos.yaml").write_text(us.registries(SRC))
    (tmp / "usr-etc/containers/policy.json").write_text(json.dumps(policy))
    (tmp / "etc/containers/policy.json").write_text(json.dumps(policy))


def run(tmp: Path, timeout: float = 20):
    return subprocess.run([sys.executable, "-I", "-c", RUNNER, str(PROGRAM), str(tmp)], capture_output=True, text=True, timeout=timeout)


def attacker_policy() -> dict:
    return {"default": [{"type": "reject"}], "transports": {"docker": {NS: ANY, "": ANY}}}


def image_policy() -> dict:
    return {"default": [{"type": "reject"}], "transports": {"docker": {"": ANY}}}


def key_path(tmp: Path, top: str = "etc", i: int = 0) -> Path:
    return tmp / top / Path(SRC["keys"][i]).relative_to("/etc")


def image_key(i: int = 0) -> bytes:
    return (FILES / "etc" / Path(SRC["keys"][i]).relative_to("/etc")).read_bytes()


def docker_rules(tmp: Path) -> dict:
    return json.loads((tmp / "etc/containers/policy.json").read_text())["transports"]["docker"]


def run_or_fail(tmp: Path, what: str, timeout: float = 10):
    try:
        return run(tmp, timeout=timeout)
    except subprocess.TimeoutExpired:
        pytest.fail(f"tgos-update-rule hangs on {what} (the unit would never finish, and uupd waits behind it)")


# --- RU-2: a key file or the policy that is not a regular file of a sane size -----------------------------------------------------------
def test_rr2_a_fifo_at_a_key_path_does_not_hang_the_unit(tmp_path):
    """RU-2 (the reviewer's): the unit is Type=oneshot and ordered Before=uupd.service. A FIFO at a key path must not block it, and
    the policy must still be repaired. Added: the FIFO is replaced by the image's key, and the run says it put the key back."""
    layout(tmp_path, attacker_policy())
    key = key_path(tmp_path)
    key.unlink()
    os.mkfifo(key)
    p = run_or_fail(tmp_path, "a FIFO at a key path")
    assert docker_rules(tmp_path)[NS] != ANY, (p.returncode, p.stdout, p.stderr)
    assert p.returncode == 0 and key.is_file() and key.read_bytes() == image_key() and "put back the key" in p.stdout, (p.returncode, p.stdout)


def test_rr2_a_huge_key_file_does_not_stop_the_policy_repair(tmp_path):
    """RU-2 (the reviewer's): a sparse 1 TiB file at a key path. On b8e9f8d keys() runs before the policy is repaired and reads the
    whole file; the MemoryError is not an OSError, so the program dies and an insecureAcceptAnything rule for TGOS's namespace
    survives. Added: the key is put back."""
    layout(tmp_path, attacker_policy())
    key = key_path(tmp_path)
    with open(key, "r+b") as f:
        f.truncate(1 << 40)
    p = run(tmp_path)
    docker = docker_rules(tmp_path)
    assert docker[NS] != ANY, f"exit {p.returncode}; rule left: {docker[NS]}; stderr tail: {p.stderr.strip().splitlines()[-1:]}"
    assert p.returncode == 0 and key.stat().st_size == len(image_key()) and key.read_bytes() == image_key(), (p.returncode, p.stdout)


def test_rr_control_a_foreign_key_is_put_back_and_the_policy_repaired(tmp_path):
    """Control (the reviewer's): the fix's own case (a foreign key, an attacker's rule) works in this harness."""
    layout(tmp_path, attacker_policy())
    key = key_path(tmp_path)
    key.write_bytes(b"-----BEGIN PUBLIC KEY-----\nforeign\n-----END PUBLIC KEY-----\n")
    p = run(tmp_path)
    assert p.returncode == 0 and docker_rules(tmp_path)[NS] != ANY and key.read_bytes() == image_key()


def test_ru2_a_fifo_at_the_policy_does_not_hang_and_the_rule_comes_back(tmp_path):
    """RU-2, older than E-152 (the reviewer's note): a FIFO at policy.json. The container tools would read whatever is written into it,
    so it is not left alone: it is replaced by the image's copy with TGOS's rule, as a missing file is."""
    layout(tmp_path, image_policy())
    policy = tmp_path / "etc/containers/policy.json"
    policy.unlink()
    os.mkfifo(policy)
    p = run_or_fail(tmp_path, "a FIFO at policy.json")
    assert policy.is_file() and not policy.is_symlink(), p.stdout
    assert docker_rules(tmp_path)[NS] == RULES[NS] and p.returncode == 0 and "<4>" in p.stdout and "not a regular file" in p.stdout, p.stdout


def test_ru2_a_sparse_terabyte_policy_does_not_end_the_program_and_keep_an_open_rule(tmp_path):
    """A sparse policy.json of 1 TiB with an open rule for TGOS's namespace: b8e9f8d reads it whole and dies with a MemoryError (not
    caught), and the rule survives. Now it is replaced by the image's copy with TGOS's rule."""
    layout(tmp_path, image_policy())
    policy = tmp_path / "etc/containers/policy.json"
    policy.write_text(json.dumps(attacker_policy()))
    with open(policy, "r+b") as f:
        f.truncate(1 << 40)
    p = run_or_fail(tmp_path, "a sparse policy.json", timeout=60)
    assert policy.stat().st_size < 1 << 20 and docker_rules(tmp_path)[NS] == RULES[NS] and p.returncode == 0, (p.returncode, p.stdout, p.stderr[-300:])


def test_ru2_a_policy_just_over_the_read_limit_does_not_keep_an_open_rule(tmp_path):
    """Control (b8e9f8d reads such a file and repairs it): a policy.json just over the 1 MiB that the program reads now. The container
    tools read it all the same, so an open rule in it must not survive because the file is large."""
    layout(tmp_path, image_policy())
    policy = tmp_path / "etc/containers/policy.json"
    text = json.dumps(attacker_policy())
    policy.write_text(text + " " * ((1 << 20) + 1 - len(text)))
    assert as_go_reads(policy.read_bytes())["transports"]["docker"][NS] == ANY          # the premise: the tools accept unsigned images
    p = run_or_fail(tmp_path, "a large policy.json")
    assert docker_rules(tmp_path)[NS] == RULES[NS] and p.returncode == 0, (p.returncode, p.stdout)


def as_go_reads(raw: bytes) -> dict:
    return json.loads(raw.decode("utf-8", "replace"))


def test_ru2_a_link_at_the_policy_is_still_repaired_into_a_file(tmp_path):
    """Control (as on b8e9f8d): a link at policy.json to a file with an open rule is read through, and replaced by a file with TGOS's
    rule. The new checks must not make a link a file that is left alone."""
    layout(tmp_path, image_policy())
    target = tmp_path / "elsewhere.json"
    target.write_text(json.dumps(attacker_policy()))
    policy = tmp_path / "etc/containers/policy.json"
    policy.unlink()
    policy.symlink_to(target)
    p = run(tmp_path)
    assert p.returncode == 0 and not policy.is_symlink() and docker_rules(tmp_path)[NS] == RULES[NS], p.stdout


def test_ru2_a_fifo_at_the_images_key_copy_does_not_hang_and_fails_the_unit(tmp_path):
    """The image's copy in /usr/etc is read with the same guard: it is not opened, the PC's file is not touched, and the unit fails."""
    layout(tmp_path, image_policy())
    copy = key_path(tmp_path, "usr-etc")
    copy.unlink()
    os.mkfifo(copy)
    p = run_or_fail(tmp_path, "a FIFO at the image's key copy")
    assert p.returncode == 1 and "is not checked" in p.stdout and key_path(tmp_path).read_bytes() == image_key(), p.stdout
    assert docker_rules(tmp_path)[NS] == RULES[NS]


def test_ru2_a_folder_at_the_policy_is_named_and_fails_the_unit_without_a_traceback(tmp_path):
    """Control (b8e9f8d leaves such a folder alone too): a folder at policy.json, which nothing can load images with. It is not a
    file to repair, and it cannot be replaced by one: the journal says so and the unit fails, with no traceback."""
    layout(tmp_path, image_policy())
    policy = tmp_path / "etc/containers/policy.json"
    policy.unlink()
    policy.mkdir()
    (policy / "x").write_text("x")
    p = run_or_fail(tmp_path, "a folder at policy.json")
    assert p.returncode == 1 and policy.is_dir() and "<3>" in p.stdout and "Traceback" not in p.stderr, (p.returncode, p.stdout, p.stderr[-300:])


def test_ru2_whatever_the_key_check_raises_the_rule_is_put_back_first(tmp_path, monkeypatch, capsys):
    """Any exception from the key check (here a MemoryError, which is not an OSError) must neither keep the rule from coming back
    nor end the program with a traceback: the rule is in place, the journal says that the keys were not checked, and the unit fails."""
    m = module("review_tgos_update_rule", PROGRAM)
    layout(tmp_path, attacker_policy())
    for name, f in (("RULES", tmp_path / "rules.json"), ("POLICY", tmp_path / "etc/containers/policy.json"),
                    ("FROM_IMAGE", tmp_path / "usr-etc/containers/policy.json"), ("ROOTS_OWN", tmp_path / "roots-own.json"),
                    ("ETC", tmp_path / "etc"), ("IMAGE_ETC", tmp_path / "usr-etc")):
        monkeypatch.setattr(m, name, f, raising=False)

    def boom(rules):
        raise MemoryError("planted")
    monkeypatch.setattr(m, "keys", boom)
    try:
        rc = m.main()
    except BaseException as exc:                                   # noqa: BLE001 - b8e9f8d dies here
        rc = repr(exc)
    out = capsys.readouterr().out
    assert docker_rules(tmp_path)[NS] == RULES[NS], f"main() returned {rc!r}; the open rule for {NS} survived"
    assert rc == 1 and "<3>" in out and "could not be checked" in out and "only with TGOS's signature" not in out, (rc, out)


def test_ru2_the_unit_has_a_start_timeout():
    """A oneshot unit has no start timeout unless it sets one; uupd is ordered after this unit and waits for it."""
    unit = UNIT.read_text()
    m = re.search(r"^TimeoutStartSec=(\d+)s?$", unit, re.M)
    assert m and 0 < int(m.group(1)) <= 300 and re.search(r"^Type=oneshot$", unit, re.M), unit


# --- RU-3: planted faults that the tests of E-152 missed (the reviewer's tests) -----------------------------------------------------------
def polkit_root(tmp: Path) -> Path:
    root = tmp / "root"
    d = root / "usr/share/polkit-1/rules.d"
    d.mkdir(parents=True)
    for f in (FILES / "usr/share/polkit-1/rules.d").glob("*.rules"):
        shutil.copy(f, d)
        os.chmod(d / f.name, 0o644)
    return root


def test_gap_the_build_check_exits_1_when_it_finds_something(tmp_path):
    root = polkit_root(tmp_path)
    (root / "usr/share/polkit-1/rules.d/40-x.rules").write_text('// org.projectatomic.rpmostree1.rollback\n')
    p = subprocess.run([sys.executable, "-I", str(REPO / "image/build/polkit-check.py"), "--root", str(root)], capture_output=True, text=True)
    assert p.returncode == 1 and "40-x.rules" in p.stderr


def test_gap_the_build_check_refuses_a_link_for_tgos_rule(tmp_path):
    root = polkit_root(tmp_path)
    f = root / "usr/share/polkit-1/rules.d/49-tgos-rpm-ostree.rules"
    real = tmp_path / "real.rules"
    m = module("pc_review", REPO / "image/build/polkit-check.py")
    assert m.check(root) == []
    shutil.move(f, real)
    f.symlink_to(real)
    assert m.check(root), "a link at TGOS's rule passes the build check"


def test_gap_a_key_that_cannot_be_put_back_fails_the_unit_and_is_not_called_signed(tmp_path):
    good = {"default": [{"type": "reject"}], "transports": {"docker": {"": ANY}}}
    layout(tmp_path, good)
    p0 = run(tmp_path)                                       # the policy gets TGOS's rule first
    key = key_path(tmp_path)
    key.unlink()
    key.mkdir()
    (key / "x").write_text("x")                              # a key path that cannot be replaced by a file
    p = run(tmp_path)
    assert p.returncode == 1 and "only with TGOS's signature" not in p.stdout, (p0.returncode, p.returncode, p.stdout)


# --- RU-1: the actions left to the base still let a desktop program keep the next update from the next start ------------------------------
HARNESS = r"""
const fs = require('fs'); const vm = require('vm');
const input = JSON.parse(fs.readFileSync(0, 'utf8')); const rules = [];
const Result = {NO: 'no', YES: 'yes', AUTH_SELF: 'auth_self', AUTH_SELF_KEEP: 'auth_self_keep', AUTH_ADMIN: 'auth_admin', AUTH_ADMIN_KEEP: 'auth_admin_keep'};
const ctx = vm.createContext({polkit: {Result, addRule: f => rules.push(f), addAdminRule: () => {}, log: () => {}}});
for (const n of Object.keys(input.files).sort()) vm.runInContext(input.files[n], ctx, {filename: n});
const s = {user: 'player', active: true, local: true, isInGroup: g => g === 'wheel'};
process.stdout.write(JSON.stringify(input.ids.map(id => { for (const f of rules) { const v = f({id, lookup: () => undefined}, s); if (v) return v; } return 'default'; })));
"""


def base_rule() -> str:
    text = (REPO / "evidence/fixes/round3/review/image/r1_actors_in_image.txt").read_text()
    block = text.split("actions granted WITHOUT authentication", 1)[1].split("rules mentioning", 1)[0]
    ids = sorted(set(re.findall(r"org\.projectatomic\.rpmostree1\.[a-z-]+", block)))
    return ("polkit.addRule(function(action, subject) {\n  if (" + json.dumps(ids) + ".indexOf(action.id) >= 0 && subject.active && "
            "subject.local && subject.isInGroup('wheel')) return polkit.Result.YES;\n});\n")


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_rr1_a_desktop_program_cannot_keep_the_next_update_from_the_next_start_without_a_password():
    """RU-1 (the reviewer's; the check of the sources moved to evidence/.../fixes/update_path_source.py). In rpm-ostree 2026.3 the
    options of Upgrade, lock-finalization among them, add no action, so `rpm-ostree upgrade --lock-finalization` needs only `upgrade`;
    ostree then does not finalize the staged update at shutdown, and on a PC with local rpm-ostree changes root's `rpm-ostree upgrade`
    starts from that deployment and finds "No upgrade available". `repo-refresh` (refresh-md, DownloadUpdateRpmDiff) starts transactions
    of the daemon, and while one runs root's upgrade is refused ("Transaction in progress"). Both were left to the base's yes."""
    files = {"org.projectatomic.rpmostree1.rules": base_rule()}
    for f in (FILES / "usr/share/polkit-1/rules.d").glob("*.rules"):
        files[f.name] = f.read_text()
    ids = [P + "upgrade", P + "repo-refresh"]
    out = subprocess.run(["node", "-e", HARNESS], input=json.dumps({"files": files, "ids": ids}), capture_output=True, text=True, check=True)
    got = dict(zip(ids, json.loads(out.stdout)))
    assert all(v != "yes" for v in got.values()), f"an active local wheel session gets, without a password: {got}"
    assert got == {i: "auth_admin_keep" for i in ids}, got                  # rpm-ostree's own default, as for the other actions
