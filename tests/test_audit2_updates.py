"""The update-path findings of the second audit of 2026-12-15 (evidence/audit-2026-12-15/second-audit/updates-audit.md): U-1, U-2
and U-3. The fixes and their record: evidence/audit-2026-12-15/second-audit/fixes/updates.md (E-152).

Ported from the auditor's proof tests (evidence/audit-2026-12-15/second-audit/proof-tests/updates/). Every test fails on the code
before the fix (dev cf58885), except the controls (a docstring that starts with "Control", and the case not-json), which check
an attack's premise or that an everyday flow keeps its result. The polkit rules are evaluated with node when it is installed
(polkitd 127 runs them with duktape, an ECMAScript 5.1 engine; node is only a stand-in for it); without node those tests skip,
and a static fallback remains for the auditor's test.
"""
from __future__ import annotations

import importlib.machinery
import importlib.util
import json
import os
import re
import shutil
import stat
import subprocess
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

REPO = Path(__file__).resolve().parents[1]
FILES = REPO / "image" / "files"


def module(name: str, path: Path):
    spec = importlib.util.spec_from_loader(name, importlib.machinery.SourceFileLoader(name, str(path)))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


us = module("audit2_update_source", REPO / "image" / "build" / "update-source.py")
SRC = us.load_source(REPO / "data" / "update-source.json")
NS = SRC["namespace"]
ANY = [{"type": "insecureAcceptAnything"}]
BAZZITE = {"default": [{"type": "reject"}], "transports": {"docker": {"": ANY}, "containers-storage": {"": ANY}}}

# --- U-1: rpm-ostree's actions and polkit ----------------------------------------------------------------------------------------------
EVIDENCE = REPO / "evidence/fixes/round3/review/image/r1_actors_in_image.txt"
BASE_RULES_NAME = "org.projectatomic.rpmostree1.rules"
OURS = FILES / "usr/share/polkit-1/rules.d/49-tgos-rpm-ostree.rules"
P = "org.projectatomic.rpmostree1."
# What these actions change for the NEXT start, without root (the auditor's three, and cancel: it stops root's transaction)
CRITICAL = [P + "rollback", P + "cleanup", P + "install-uninstall-packages", P + "cancel"]
# What keeps root's update from the next start (the review of E-152, RU-1): `rpm-ostree upgrade --lock-finalization` (upgrade) loads the
# newest version locked, and on the rpm-ostree path root's upgrade then finds "No upgrade available"; a download (repo-refresh) keeps the
# daemon busy, and root's upgrade is refused with "Transaction in progress"
UPDATE_STOPPERS = [P + "upgrade", P + "repo-refresh"]
# Every action of rpm-ostree 2026.3's .policy that changes what the next start runs, removes a way back or stops an update (D-071)
NEXT_START = CRITICAL + UPDATE_STOPPERS + [P + a for a in ("install-local-packages", "override", "deploy", "rebase", "bootconfig",
                                                            "finalize-deployment", "repo-modify")]
# Left to the base: the daemon's configuration, and registering as a client (every rpm-ostree command, `rpm-ostree status` too)
EVERYDAY = [P + a for a in ("reload-daemon", "client-management")]


def base_grants() -> list[str]:
    text = EVIDENCE.read_text()
    block = text.split("== rpm-ostree polkit rule: actions granted WITHOUT authentication", 1)[1].split("rules mentioning", 1)[0]
    return re.findall(r"org\.projectatomic\.rpmostree1\.[a-z-]+", block)


def base_rule_js(ids: list[str], condition: str = "subject.active && subject.local && subject.isInGroup('wheel')") -> str:
    """The base's rule, rebuilt from the recorded list of actions; the subject conditions are the most restrictive plausible ones
    (active, local, wheel), as in the auditor's test. Only the list of actions is recorded, not the conditions."""
    return ("polkit.addRule(function(action, subject) {\n"
            f"  if ({json.dumps(ids)}.indexOf(action.id) >= 0 && {condition})\n"
            "    return polkit.Result.YES;\n});\n")


def tgos_rule_files() -> dict[str, str]:
    out = {}
    for d in (FILES / "usr/share/polkit-1/rules.d", FILES / "etc/polkit-1/rules.d"):
        for f in sorted(d.glob("*.rules")) if d.is_dir() else []:
            out[f.name] = f.read_text()
    for f in sorted((REPO / "packaging/dashboard").glob("*.rules")):     # none since the dashboard fix (KI-95, D-073)
        out[f.name] = f.read_text()
    return out


# polkitd 127 runs every *.rules file in the order of the file names (polkitbackendcommon.c, rules_file_name_cmp), and the first
# rule that returns a result decides. Root is never asked: polkitd authorizes uid 0 for everything before the rules
# (polkitbackendinteractiveauthority.c), and rpm-ostreed authorizes uid 0 before it asks polkit (rpmostreed-sysroot.cxx).
NODE_HARNESS = r"""
const fs = require('fs'); const vm = require('vm');
const input = JSON.parse(fs.readFileSync(0, 'utf8'));
const rules = [];
const Result = {NO: 'no', YES: 'yes', AUTH_SELF: 'auth_self', AUTH_SELF_KEEP: 'auth_self_keep', AUTH_ADMIN: 'auth_admin', AUTH_ADMIN_KEEP: 'auth_admin_keep', NOT_HANDLED: null};
const polkit = {Result, addRule: f => rules.push(f), addAdminRule: () => {}, log: () => {}, spawn: () => { throw new Error('spawn'); }};
const ctx = vm.createContext({polkit});
for (const name of Object.keys(input.files).sort()) vm.runInContext(input.files[name], ctx, {filename: name});
const out = [];
for (const q of input.queries) {
  const subject = {user: q.user, active: q.active, local: q.local, isInGroup: g => q.groups.indexOf(g) >= 0};
  const action = {id: q.id, lookup: k => (q.details || {})[k]};
  let r = 'default (the .policy file decides)';
  for (const f of rules) { const v = f(action, subject); if (v !== undefined && v !== null) { r = v; break; } }
  out.push(r);
}
process.stdout.write(JSON.stringify(out));
"""
PLAYER = {"user": "player", "active": True, "local": True, "groups": ["wheel", "player"]}     # the installer's first account: an administrator
needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="needs node to run the polkit rules")


def evaluate(files: dict[str, str], ids: list[str], subject: dict = PLAYER, details: dict | None = None) -> dict[str, str]:
    queries = [dict(subject, id=i, details=details or {}) for i in ids]
    p = subprocess.run([shutil.which("node"), "-e", NODE_HARNESS], input=json.dumps({"files": files, "queries": queries}),
                       capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, p.stderr
    return dict(zip(ids, json.loads(p.stdout)))


def with_base(ids: list[str] | None = None, condition: str | None = None) -> dict[str, str]:
    files = tgos_rule_files()
    files[BASE_RULES_NAME] = base_rule_js(base_grants() if ids is None else ids, *([condition] if condition else []))
    return files


def test_u1_the_recorded_base_rule_grants_rollback_cleanup_and_install_without_a_password():
    """Control: the precondition, from the repository's own record of the TGOS image (not a fault of the test)."""
    granted = base_grants()
    assert set(CRITICAL) <= set(granted) and set(UPDATE_STOPPERS) <= set(granted) and set(EVERYDAY) <= set(granted), granted


def test_u1_a_desktop_process_cannot_change_the_next_start_without_an_administrators_password():
    """The auditor's test, with cancel added."""
    files = with_base()
    if shutil.which("node"):
        got = evaluate(files, CRITICAL)
    else:   # static fallback: some TGOS rule that polkitd reads before the base's must name the action and ask for a password
        before = [src for name, src in sorted(files.items()) if name < BASE_RULES_NAME]
        got = {a: ("auth_admin" if any(a in s and "AUTH_ADMIN" in s for s in before) else "yes") for a in CRITICAL}
    bad = {a: r for a, r in got.items() if r not in ("auth_admin", "auth_admin_keep", "no")}
    assert not bad, ("without a password the active desktop user (wheel) may: " + json.dumps(bad) +
                     ". `rpm-ostree rollback` makes the previous deployment the next start; `rpm-ostree cleanup -p` drops a loaded update")


@needs_node
@pytest.mark.parametrize("subject, want", [
    (PLAYER, "auth_admin_keep"),                                                                        # rpm-ostree's own default for an active local session
    ({"user": "guest", "active": True, "local": True, "groups": ["guest"]}, "auth_admin_keep"),        # not an administrator: an administrator's password
    ({"user": "player", "active": False, "local": True, "groups": ["wheel"]}, "auth_admin"),          # an inactive session: asked every time
    ({"user": "player", "active": True, "local": False, "groups": ["wheel"]}, "auth_admin")])         # remote (ssh): asked every time
def test_u1_every_action_that_changes_the_next_start_gets_rpm_ostrees_own_defaults_back(subject, want):
    """Also if a later base answers yes for all of them and for everybody: TGOS's file is read first."""
    got = evaluate(with_base(NEXT_START + EVERYDAY, "true"), NEXT_START, subject)
    assert got == {a: want for a in NEXT_START}, got


@needs_node
def test_u1_status_and_the_dashboard_ask_nothing_new():
    """Control (holds before and after the fix): reloading the daemon and registering as a client (every rpm-ostree command,
    `rpm-ostree status` too) stay as the base has them. The rule answers nothing about the dashboard: since the dashboard fix
    (KI-95, D-073) its trigger's action and systemd's `manage-units` are decided by their .policy files, not by a rule. The daily
    update and the updater app's "Start update" run as root, which polkitd and rpm-ostree's daemon never ask."""
    assert evaluate(with_base(), EVERYDAY) == {a: "yes" for a in EVERYDAY}
    for action, details in (("org.tgos.dashboard.trigger", {}),
                            ("org.freedesktop.systemd1.manage-units", {"unit": "tgos-status.service", "verb": "start"})):
        got = evaluate(with_base(), [action], details=details)
        assert got == {action: "default (the .policy file decides)"}, (action, got)


def test_u1_the_rule_is_ecmascript_5_and_runs():
    """polkitd 127 runs the rules with duktape (ECMAScript 5.1). A rules file that it cannot run is skipped with a line in the
    journal: then the base's yes would decide again."""
    text = OURS.read_text()
    code = re.sub(r"//[^\n]*", "", text)
    assert not re.search(r"=>|\blet\b|\bconst\b|`|\bclass\b|\.\.\.|\.includes\(", code), "not ECMAScript 5.1"
    assert code.count("polkit.addRule(") == 1 and "polkit.spawn" not in code
    if shutil.which("node"):
        p = subprocess.run([shutil.which("node"), "-e", "new (require('vm').Script)(require('fs').readFileSync(0, 'utf8'))"],
                           input=text, capture_output=True, text=True, timeout=60)
        assert p.returncode == 0, p.stderr


def test_u1_the_rule_is_read_before_the_bases_and_installed_from_the_image_files():
    """polkitd sorts the files of all rules.d folders by name (strcmp): 49-... before 50-default.rules and Bazzite's file. build.sh
    installs every file of image/files outside usr/bin and usr/libexec with mode 0644, and a folder that the base has keeps its
    owner and mode (polkit's rules.d, for one, may be polkitd's with mode 0700); the check of the rules runs after the packaging hooks."""
    assert OURS.name < "50-default.rules" < BASE_RULES_NAME
    build = (REPO / "image/build/build.sh").read_text()
    assert re.search(r'^  \[\[ -d "/\$d" \]\] \|\| install -d -m 0755 "/\$d"; done$', build, re.M), "an existing folder would get mode 0755"
    assert build.index('bash "$inst" /') < build.index('python3 "$CTX/image/build/polkit-check.py"') < build.index("# --- 8. self-checks")


@pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")
def test_u1_the_builds_step_3_installs_the_rule_and_keeps_the_bases_folder(tmp_path):
    """build.sh's step 3, run on a root where polkit's rules.d is the base's, with mode 0700: the folder keeps its mode, the rule
    gets 0644, and a folder that the base lacks is made with 0755."""
    from test_gamemoderun_shim import step3
    ctx = tmp_path / "ctx"
    shutil.copytree(FILES, ctx / "image" / "files", ignore=shutil.ignore_patterns("__pycache__"))
    root = tmp_path / "root"
    rules = root / "usr/share/polkit-1/rules.d"
    rules.mkdir(parents=True)
    rules.chmod(0o700)
    done = step3(root, ctx)
    assert done.returncode == 0, done.stderr
    assert stat.S_IMODE(rules.stat().st_mode) == 0o700 and stat.S_IMODE((rules / OURS.name).stat().st_mode) == 0o644
    assert (rules / OURS.name).read_bytes() == OURS.read_bytes() and stat.S_IMODE((root / "usr/libexec/tgos").stat().st_mode) == 0o755


DEFAULT_RULES = "polkit.addAdminRule(function(action, subject) { return ['unix-group:wheel']; });\n"


def polkit_check():
    """The build's check, for which the rebuilt rule of the base is one that somebody has read."""
    pc = module("polkit_check", REPO / "image/build/polkit-check.py")
    pc.READ_RULES = {**pc.READ_RULES, BASE_RULES_NAME: pc.fingerprint(base_rule_js(base_grants())), "50-default.rules": pc.fingerprint(DEFAULT_RULES)}
    return pc


def polkit_root(tmp_path: Path) -> Path:
    root = tmp_path / "root"
    rules = root / "usr/share/polkit-1/rules.d"
    rules.mkdir(parents=True)
    for f in OURS.parent.glob("*.rules"):
        shutil.copy(f, rules / f.name)
        (rules / f.name).chmod(0o644)
    (rules / "50-default.rules").write_text(DEFAULT_RULES)
    (rules / BASE_RULES_NAME).write_text(base_rule_js(base_grants()))
    (root / "etc/polkit-1/rules.d").mkdir(parents=True)
    return root


@pytest.mark.parametrize("change, says", [
    (None, None),
    (("usr/share/polkit-1/rules.d/40-ublue.rules", base_rule_js([P + "rollback"])), "40-ublue.rules"),
    (("etc/polkit-1/rules.d/10-mine.rules", "// org.projectatomic.rpmostree1.cleanup\n"), "10-mine.rules"),
    (("etc/polkit-1/rules.d/49-tgos-rpm-ostree.rules", base_rule_js([P + "cleanup"])), "etc/polkit-1/rules.d/49-tgos-rpm-ostree.rules"),
    (("usr/share/polkit-1/rules.d/60-later.rules", base_rule_js([P + "rollback"])), None),               # read after TGOS's: TGOS's decides
    (("usr/share/polkit-1/rules.d/40-other.rules", "polkit.addRule(function(a, s) {});\n"), None),       # names no action of rpm-ostree
    ("missing", "is missing"), ("0600", "mode 0644")])
def test_u1_the_build_stops_if_a_rule_could_decide_before_tgos(tmp_path, change, says):
    pc = polkit_check()
    root = polkit_root(tmp_path)
    ours = root / "usr/share/polkit-1/rules.d" / OURS.name
    if change == "missing":
        ours.unlink()
    elif change == "0600":
        ours.chmod(0o600)
    elif change:
        (root / change[0]).write_text(change[1])
    found = pc.check(root)
    found = [f for f in found if "answers yes or names administrators" not in f]         # E-488: a yes that nobody has read stops the build too (tests/test_polkit_check.py)
    assert (found == []) if says is None else (len(found) == 1 and says in found[0]), found


def test_u1_the_image_files_pass_the_build_check(tmp_path):
    """The check itself passes TGOS's files as build.sh lays them out, with the dashboard's files and the base's file (on the old
    code there is neither the check nor the rule)."""
    pc = polkit_check()
    root = polkit_root(tmp_path)
    for f in (REPO / "packaging/dashboard").glob("*.rules"):     # none since the dashboard fix (KI-95, D-073)
        shutil.copy(f, root / "usr/share/polkit-1/rules.d")
    assert pc.check(root) == []


# --- U-2 and U-3: tgos-update-rule -----------------------------------------------------------------------------------------------------
def run_rule(tmp_path: Path, monkeypatch, raw_policy: bytes | None, image_policy: bytes | None = None, keys: dict | None = None, prepare=None):
    """tgos-update-rule with the PC's /etc and the image's /usr/etc under TMP_PATH. KEYS: {name: bytes or None} for the PC's
    /etc/pki/containers; by default the image's own keys. PREPARE(tmp_path) runs after that, before the program. Returns (exit
    status, the PC's policy.json bytes or None)."""
    m = module("audit2_tgos_update_rule", FILES / "usr/libexec/tgos/tgos-update-rule")
    etc, image_etc = tmp_path / "etc", tmp_path / "usr-etc"
    for d in (etc / "containers", etc / "pki/containers", image_etc / "containers", image_etc / "pki/containers"):
        d.mkdir(parents=True, exist_ok=True)
    (tmp_path / "rules.json").write_text(json.dumps(us.rules_for(SRC)))
    if raw_policy is not None:
        (etc / "containers/policy.json").write_bytes(raw_policy)
    if image_policy is not None:
        (image_etc / "containers/policy.json").write_bytes(image_policy)
    for k in SRC["keys"] + SRC["dev"].get("keys", []):
        rel = Path(k).relative_to("/etc")
        shutil.copy(FILES / "etc" / rel, image_etc / rel)
        mine = (keys or {}).get(rel.name, (FILES / "etc" / rel).read_bytes())
        if mine is not None:
            (etc / rel).write_bytes(mine)
    for d in (etc, image_etc):
        (d / "containers/registries.d").mkdir(exist_ok=True)
        (d / "containers/registries.d/tgos.yaml").write_text(us.registries(SRC))
    for name, f in (("RULES", tmp_path / "rules.json"), ("POLICY", etc / "containers/policy.json"),
                    ("FROM_IMAGE", image_etc / "containers/policy.json"), ("ROOTS_OWN", tmp_path / "roots-own.json")):
        monkeypatch.setattr(m, name, f)
    monkeypatch.setattr(m, "ETC", etc, raising=False)                # the fix's names; the old program has none and ignores them
    monkeypatch.setattr(m, "IMAGE_ETC", image_etc, raising=False)
    monkeypatch.setattr(m, "ROOT_UID", os.geteuid(), raising=False)   # the files of the test are the test user's, as root's are on a PC
    if prepare:
        prepare(tmp_path)
    try:
        rc = m.main()
    except Exception as exc:                                         # the old program dies this way (no handler around read_text)
        rc = repr(exc)
    p = etc / "containers/policy.json"
    return rc, p.read_bytes() if p.exists() else None


def as_containers_image_reads_it(raw: bytes) -> dict:
    """Go's encoding/json: invalid UTF-8 inside a string becomes U+FFFD, no error (go-invalid-utf8.txt)."""
    return json.loads(raw.decode("utf-8", "replace"))


def latin1(policy: dict) -> bytes:
    return json.dumps(policy, indent=4).encode().replace(b"PLACEHOLDER", b"caf\xe9")      # Latin-1 'e acute', not UTF-8


def test_u2_a_policy_that_containers_image_reads_gets_tgos_rule_back_even_with_a_non_utf8_byte(tmp_path, monkeypatch, capsys):
    policy = {"default": [{"type": "reject"}],
              "transports": {"docker": {NS: ANY, "registry.example.org/PLACEHOLDER": [{"type": "reject"}], "": ANY}}}
    raw = latin1(policy)
    assert as_containers_image_reads_it(raw)["transports"]["docker"][NS] == ANY                   # unsigned TGOS images accepted
    rc, after = run_rule(tmp_path, monkeypatch, raw)
    docker = as_containers_image_reads_it(after)["transports"]["docker"]
    assert docker[NS] == us.rules_for(SRC)[NS], f"tgos-update-rule returned {rc!r} and left {docker[NS]} for {NS}"
    out = capsys.readouterr().out
    assert rc == 0 and "<4>" in out and "not UTF-8" in out and "put back the rule" in out
    assert after.decode("utf-8") and docker["registry.example.org/caf�"] == [{"type": "reject"}] and docker[""] == ANY   # the owner's rules stay, as read


def test_u2_a_right_file_with_a_non_utf8_byte_is_named_and_not_written(tmp_path, monkeypatch, capsys):
    policy = us.with_rules(BAZZITE, SRC)
    policy["transports"]["docker"]["registry.example.org/PLACEHOLDER"] = [{"type": "reject"}]
    rc, after = run_rule(tmp_path, monkeypatch, latin1(policy))
    out = capsys.readouterr().out
    assert rc == 0 and after == latin1(policy) and "not UTF-8" in out and "only with TGOS's signature" in out, (rc, out)


def test_u2_the_images_copy_is_read_the_same_way_when_the_file_is_missing(tmp_path, monkeypatch, capsys):
    policy = json.loads(json.dumps(BAZZITE))
    policy["transports"]["docker"]["registry.example.org/PLACEHOLDER"] = [{"type": "reject"}]
    rc, after = run_rule(tmp_path, monkeypatch, None, image_policy=latin1(policy))
    assert rc == 0 and as_containers_image_reads_it(after)["transports"]["docker"][NS] == us.rules_for(SRC)[NS], (rc, after)
    assert "the file was missing" in capsys.readouterr().out


@pytest.mark.parametrize("raw", [b'{"default": [{"type": "reject"}], "transports": {"docker": {}}}\xe9', b"{ not json"],
                         ids=["byte-outside-a-string", "not-json"])
def test_u2_a_file_that_nothing_can_read_is_still_left_alone(tmp_path, monkeypatch, capsys, raw):
    """A byte that is not UTF-8 outside a string is not JSON for Go either, so containers/image loads nothing with that file: it is
    left alone and named, as a file that is not JSON (the control, not-json). The old program died there with a traceback."""
    rc, after = run_rule(tmp_path, monkeypatch, raw)
    assert rc == 1 and after == raw and "cannot be read" in capsys.readouterr().out


def foreign_key() -> bytes:
    return ec.generate_private_key(ec.SECP256R1()).public_key().public_bytes(serialization.Encoding.PEM,
                                                                              serialization.PublicFormat.SubjectPublicKeyInfo)


def trusted_on_the_pc(tmp_path: Path, raw_policy: bytes) -> list[bytes]:
    rule = json.loads(raw_policy)["transports"]["docker"][NS][0]
    return sorted((tmp_path / "etc" / Path(p).relative_to("/etc")).read_bytes() for p in rule.get("keyPaths") or [rule["keyPath"]])


IMAGE_KEYS = sorted((FILES / "etc" / Path(k).relative_to("/etc")).read_bytes() for k in SRC["keys"])


def test_u3_tgos_update_rule_says_signed_while_the_trusted_key_is_somebody_elses(tmp_path, monkeypatch, capsys):
    """The auditor's test, with the fix's harness: /etc is the PC's (a foreign key at both of TGOS's key paths), /usr/etc the image's."""
    foreign = foreign_key()
    rc, after = run_rule(tmp_path, monkeypatch, json.dumps(us.with_rules(BAZZITE, SRC)).encode(),
                         keys={"tgos-updates.pub": foreign, "tgos-updates-backup.pub": foreign})
    said = capsys.readouterr().out.strip()
    assert trusted_on_the_pc(tmp_path, after) == IMAGE_KEYS, (f"tgos-update-rule exit {rc}, said {said!r}; the rule for {NS} trusts a key "
                                                             "that is not in the image (a changed /etc/pki/containers file survives every update)")
    assert rc == 0 and "only with TGOS's signature" not in said and said.count("put back the key") == 2


@pytest.mark.parametrize("change", ["missing", "link", "other"])
def test_u3_a_missing_or_linked_key_is_put_back(tmp_path, monkeypatch, capsys, change):
    """A key that is missing, a link (even to the right content: its target can change between two starts), or one with other bytes."""
    name = "tgos-updates-backup.pub"
    right = (FILES / "etc/pki/containers" / name).read_bytes()

    def link(t: Path):
        (t / "elsewhere.pub").write_bytes(right)
        (t / "etc/pki/containers" / name).symlink_to(t / "elsewhere.pub")
    keys = {name: right + b"\n" if change == "other" else None}
    rc, _ = run_rule(tmp_path, monkeypatch, json.dumps(us.with_rules(BAZZITE, SRC)).encode(), keys=keys,
                     prepare=link if change == "link" else None)
    key = tmp_path / "etc/pki/containers" / name
    assert rc == 0 and not key.is_symlink() and key.read_bytes() == right, (rc, key.is_symlink())
    assert stat.S_IMODE(key.stat().st_mode) == 0o644 and "put back the key" in capsys.readouterr().out


def test_u3_keys_that_are_the_images_are_not_written(tmp_path, monkeypatch, capsys):
    """Control: the PC of nearly everybody. Nothing is written, and the journal says that updates need TGOS's signature."""
    before = {}

    def note(t: Path):
        before.update({p.name: p.stat().st_ino for p in (t / "etc/pki/containers").iterdir()})
    rc, _ = run_rule(tmp_path, monkeypatch, json.dumps(us.with_rules(BAZZITE, SRC)).encode(), prepare=note)
    after = {p.name: p.stat().st_ino for p in (tmp_path / "etc/pki/containers").iterdir()}
    assert rc == 0 and len(before) == len(SRC["keys"] + SRC["dev"].get("keys", [])) and after == before and "only with TGOS's signature" in capsys.readouterr().out


def test_u3_without_the_images_copy_nothing_is_written_and_the_journal_says_so(tmp_path, monkeypatch, capsys):
    """The image's /usr/etc lacks its key (a later backend without /usr/etc, for example): the PC's file is not touched, and the
    program says so and ends with an error, so that the unit shows as failed."""
    foreign = foreign_key()
    rc, _ = run_rule(tmp_path, monkeypatch, json.dumps(us.with_rules(BAZZITE, SRC)).encode(), keys={"tgos-updates.pub": foreign},
                     prepare=lambda t: (t / "usr-etc/pki/containers/tgos-updates.pub").unlink())
    out = capsys.readouterr().out
    assert rc == 1 and (tmp_path / "etc/pki/containers/tgos-updates.pub").read_bytes() == foreign
    assert "<3>" in out and "is not checked" in out and "only with TGOS's signature" not in out


def test_u3_the_service_may_write_the_key_folder_and_the_keys_are_in_the_images_etc():
    """The service runs with ProtectSystem=strict: it may write /etc/containers and, if it exists, /etc/pki/containers. The rule's
    keys are files of the image's /etc (so ostree keeps the image's copy in /usr/etc) and their contents are the shipped keys."""
    unit = (FILES / "usr/lib/systemd/system/tgos-update-rule.service").read_text()
    assert re.search(r"^ReadWritePaths=/etc/containers -/etc/pki/containers$", unit, re.M), unit
    assert all(k.startswith("/etc/pki/containers/") and (FILES / k.lstrip("/")).is_file() for k in SRC["keys"] + SRC["dev"].get("keys", []))
