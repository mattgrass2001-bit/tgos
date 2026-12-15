"""Independent review of local/fix-updates (b8e9f8d): reproducing tests. Run from the worktree's root:

    PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider <review>/tests/test_review_updates.py

TGOS_REPO may point at another checkout (a copy with planted faults, or the base cf58885)."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

REPO = Path(os.environ.get("TGOS_REPO", Path.cwd()))
FILES = REPO / "image" / "files"
PROGRAM = FILES / "usr/libexec/tgos/tgos-update-rule"
SRC = json.loads((REPO / "data/update-source.json").read_text())
NS = SRC["namespace"]
ANY = [{"type": "insecureAcceptAnything"}]


def rules() -> dict:
    sys.path.insert(0, str(REPO / "image/build"))
    import importlib.machinery, importlib.util
    spec = importlib.util.spec_from_loader("us", importlib.machinery.SourceFileLoader("us", str(REPO / "image/build/update-source.py")))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m.rules_for(m.load_source(REPO / "data/update-source.json"))


RUNNER = textwrap.dedent("""
    import importlib.machinery, importlib.util, sys
    from pathlib import Path
    prog, root = sys.argv[1], Path(sys.argv[2])
    spec = importlib.util.spec_from_loader("rule", importlib.machinery.SourceFileLoader("rule", prog))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    m.RULES, m.POLICY, m.FROM_IMAGE, m.ROOTS_OWN = root/"rules.json", root/"etc/containers/policy.json", root/"usr-etc/containers/policy.json", root/"roots-own.json"
    m.ETC, m.IMAGE_ETC = root/"etc", root/"usr-etc"
    sys.exit(m.main())
""")


def layout(tmp: Path, policy: dict) -> None:
    (tmp / "rules.json").write_text(json.dumps(rules()))
    for top in ("etc", "usr-etc"):
        (tmp / top / "containers").mkdir(parents=True)
        (tmp / top / "pki/containers").mkdir(parents=True)
        for k in SRC["keys"]:
            rel = Path(k).relative_to("/etc")
            shutil.copy(FILES / "etc" / rel, tmp / top / rel)
    (tmp / "usr-etc/containers/policy.json").write_text(json.dumps(policy))
    (tmp / "etc/containers/policy.json").write_text(json.dumps(policy))


def run(tmp: Path, timeout: float = 20):
    return subprocess.run([sys.executable, "-I", "-c", RUNNER, str(PROGRAM), str(tmp)], capture_output=True, text=True, timeout=timeout)


def attacker_policy() -> dict:
    return {"default": [{"type": "reject"}], "transports": {"docker": {NS: ANY, "": ANY}}}


def test_rr2_a_fifo_at_a_key_path_does_not_hang_the_unit(tmp_path):
    """RU-2: the unit is Type=oneshot (no start timeout by default) and ordered Before=uupd.service. A FIFO at a key path must not
    block it, and the policy must still be repaired."""
    layout(tmp_path, attacker_policy())
    key = tmp_path / "etc" / Path(SRC["keys"][0]).relative_to("/etc")
    key.unlink(); os.mkfifo(key)
    try:
        p = run(tmp_path, timeout=10)
    except subprocess.TimeoutExpired:
        pytest.fail("tgos-update-rule hangs on a FIFO at a key path (the unit would never finish, uupd waits behind it)")
    docker = json.loads((tmp_path / "etc/containers/policy.json").read_text())["transports"]["docker"]
    assert docker[NS] != ANY, (p.returncode, p.stdout, p.stderr)


def test_rr2_a_huge_key_file_does_not_stop_the_policy_repair(tmp_path):
    """RU-2: a sparse 1 TiB file at a key path. keys() runs before the policy is repaired and reads the whole file; the MemoryError
    is not an OSError, so the program dies and an insecureAcceptAnything rule for TGOS's namespace survives."""
    layout(tmp_path, attacker_policy())
    key = tmp_path / "etc" / Path(SRC["keys"][0]).relative_to("/etc")
    with open(key, "r+b") as f:
        f.truncate(1 << 40)
    p = run(tmp_path)
    docker = json.loads((tmp_path / "etc/containers/policy.json").read_text())["transports"]["docker"]
    assert docker[NS] != ANY, f"exit {p.returncode}; rule left: {docker[NS]}; stderr tail: {p.stderr.strip().splitlines()[-1:]}"


def test_rr_control_a_foreign_key_is_put_back_and_the_policy_repaired(tmp_path):
    """Control: the fix's own case (a foreign key, an attacker's rule) works in this harness."""
    layout(tmp_path, attacker_policy())
    key = tmp_path / "etc" / Path(SRC["keys"][0]).relative_to("/etc")
    key.write_bytes(b"-----BEGIN PUBLIC KEY-----\nforeign\n-----END PUBLIC KEY-----\n")
    p = run(tmp_path)
    docker = json.loads((tmp_path / "etc/containers/policy.json").read_text())["transports"]["docker"]
    assert p.returncode == 0 and docker[NS] != ANY and key.read_bytes() == (FILES / "etc" / Path(SRC["keys"][0]).relative_to("/etc")).read_bytes()


# --- RU-1: the actions left to the base still let a desktop program keep the next update from the next start -------------------------
SOURCES = Path(os.environ.get("RPM_OSTREE_SRC", "<review>/src"))
P = "org.projectatomic.rpmostree1."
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
    ids = sorted(set(__import__("re").findall(r"org\.projectatomic\.rpmostree1\.[a-z-]+", block)))
    return ("polkit.addRule(function(action, subject) {\n  if (" + json.dumps(ids) + ".indexOf(action.id) >= 0 && subject.active && "
            "subject.local && subject.isInGroup('wheel')) return polkit.Result.YES;\n});\n")


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_rr1_a_desktop_program_cannot_keep_the_next_update_from_the_next_start_without_a_password():
    """RU-1. Read in rpm-ostree 2026.3 (rpmostreed-os.cxx os_authorize_method): Upgrade's and UpdateDeployment's options, among
    them lock-finalization, add no action, so `rpm-ostree upgrade --lock-finalization` needs only `upgrade`; ostree 2026.x then
    does not finalize the staged update at shutdown ("Not finalizing; deployment is locked for finalization"). DownloadUpdateRpmDiff
    needs only `repo-refresh` and pulls the whole container image (pull_base -> pull_container); afterwards `bootc upgrade --check`
    (bootc 1.17.1) says "No changes in:" (ostree-ext prepare: AlreadyPresent), and uupd 1.5.10 skips the system update. Both
    actions are left to the base's yes."""
    if (SOURCES / "rpmostreed-os.cxx").exists():
        os_src = (SOURCES / "rpmostreed-os.cxx").read_text()
        assert '"Upgrade") == 0' in os_src and "lock-finalization" not in os_src           # the option is never looked at for authorization
        assert '"DownloadUpdateRpmDiff") == 0' in os_src and P + "repo-refresh" in os_src
    files = {"org.projectatomic.rpmostree1.rules": base_rule()}
    for f in (FILES / "usr/share/polkit-1/rules.d").glob("*.rules"):
        files[f.name] = f.read_text()
    ids = [P + "upgrade", P + "repo-refresh"]
    out = subprocess.run(["node", "-e", HARNESS], input=json.dumps({"files": files, "ids": ids}), capture_output=True, text=True, check=True)
    got = dict(zip(ids, json.loads(out.stdout)))
    assert all(v != "yes" for v in got.values()), f"an active local wheel session gets, without a password: {got}"
