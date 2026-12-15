"""U-1: a process of the desktop user, without root and without a password, can make the next start run the previous
(older) TGOS deployment, drop every loaded update, or layer packages, through rpm-ostree's D-Bus API.

The base image ships /usr/share/polkit-1/rules.d/org.projectatomic.rpmostree1.rules, which answers YES (no
authentication) for, among others, org.projectatomic.rpmostree1.rollback, .cleanup and .install-uninstall-packages.
The repository's own record of the TGOS image shows the list (evidence/fixes/round3/review/image/r1_actors_in_image.txt,
run inside localhost/tgos:dev2 and tgos-nvidia:dev). TGOS ships no polkit rule that asks for an administrator's password
for these actions, so:

  rpm-ostree rollback        -> the next start runs the previous deployment (an older signed TGOS, D-028/KI-29: `met`)
  rpm-ostree cleanup -p      -> the update that uupd loaded is dropped before the restart, every day
  rpm-ostree install <pkg>   -> a package from the enabled repositories is part of the next start, and the PC moves to
                                the rpm-ostree update path (KI-08, D-014: the "stable back" brake stops at a base change)

The test evaluates the polkit rules in polkitd's order (file name, across /etc and /usr/share) with node, for a member of
`wheel` (the installer's first account is an administrator) in an active local session. The base's rule is rebuilt from the
recorded action list. It fails while no TGOS rule sorted before the base's file asks for authentication.
Run: cd <repo> && PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider evidence/audit-2026-12-15/second-audit/proof-tests/updates/
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest
import tgos

REPO = Path(tgos.__file__).resolve().parents[2]
EVIDENCE = REPO / "evidence/fixes/round3/review/image/r1_actors_in_image.txt"
BASE_RULES_NAME = "org.projectatomic.rpmostree1.rules"
# What these actions change for the NEXT start, without root.
CRITICAL = ["org.projectatomic.rpmostree1.rollback", "org.projectatomic.rpmostree1.cleanup",
            "org.projectatomic.rpmostree1.install-uninstall-packages"]


def base_grants() -> list[str]:
    text = EVIDENCE.read_text()
    block = text.split("== rpm-ostree polkit rule: actions granted WITHOUT authentication", 1)[1].split("rules mentioning", 1)[0]
    return re.findall(r"org\.projectatomic\.rpmostree1\.[a-z-]+", block)


def base_rule_js(ids: list[str]) -> str:
    # Rebuilt from the recorded list; the subject conditions are the most restrictive plausible ones (active, local, wheel).
    return ("polkit.addRule(function(action, subject) {\n"
            f"  if ({json.dumps(ids)}.indexOf(action.id) >= 0 && subject.active && subject.local && subject.isInGroup('wheel'))\n"
            "    return polkit.Result.YES;\n});\n")


def tgos_rule_files() -> dict[str, str]:
    out = {}
    for d in (REPO / "image/files/usr/share/polkit-1/rules.d", REPO / "image/files/etc/polkit-1/rules.d"):
        for f in sorted(d.glob("*.rules")) if d.is_dir() else []:
            out[f.name] = f.read_text()
    out["50-tgos-dashboard.rules"] = (REPO / "packaging/dashboard/50-tgos-dashboard.rules").read_text()
    return out


NODE_HARNESS = r"""
const fs = require('fs'); const vm = require('vm');
const files = JSON.parse(fs.readFileSync(0, 'utf8'));
const rules = [];
const Result = {NO: 'no', YES: 'yes', AUTH_SELF: 'auth_self', AUTH_SELF_KEEP: 'auth_self_keep', AUTH_ADMIN: 'auth_admin', AUTH_ADMIN_KEEP: 'auth_admin_keep', NOT_HANDLED: null};
const polkit = {Result, addRule: f => rules.push(f), addAdminRule: () => {}, log: () => {}, spawn: () => { throw new Error('spawn'); }};
const ctx = vm.createContext({polkit});
for (const name of Object.keys(files).sort()) vm.runInContext(files[name].src, ctx, {filename: name});
const subject = {user: 'player', active: true, local: true, isInGroup: g => g === 'wheel' || g === 'player'};
const out = {};
for (const id of files.__ids__.ids) {
  const action = {id, lookup: () => undefined};
  let r = 'default (the .policy file decides)';
  for (const f of rules) { const v = f(action, subject); if (v !== undefined && v !== null) { r = v; break; } }
  out[id] = r;
}
process.stdout.write(JSON.stringify(out));
"""


def evaluate(files: dict[str, str], ids: list[str]) -> dict[str, str]:
    payload = {name: {"src": src} for name, src in files.items()}
    payload["__ids__"] = {"src": "", "ids": ids}
    p = subprocess.run([shutil.which("node"), "-e", NODE_HARNESS], input=json.dumps(payload), capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


def test_u1_the_recorded_base_rule_grants_rollback_cleanup_and_install_without_a_password():
    """The precondition, from the repository's own record of the TGOS image (not a fault of the test)."""
    granted = base_grants()
    assert set(CRITICAL) <= set(granted), granted


def test_u1_a_desktop_process_cannot_change_the_next_start_without_an_administrators_password():
    files = tgos_rule_files()
    files[BASE_RULES_NAME] = base_rule_js(base_grants())
    if shutil.which("node"):
        got = evaluate(files, CRITICAL)
    else:   # static fallback: some TGOS rule that polkitd reads before the base's must name the action and ask for a password
        before = [src for name, src in sorted(files.items()) if name < BASE_RULES_NAME and name != BASE_RULES_NAME]
        got = {a: ("auth_admin" if any(a in s and "AUTH_ADMIN" in s for s in before) else "yes") for a in CRITICAL}
    bad = {a: r for a, r in got.items() if r not in ("auth_admin", "auth_admin_keep", "no")}
    assert not bad, ("without a password the active desktop user (wheel) may: " + json.dumps(bad) +
                     ". `rpm-ostree rollback` makes the previous deployment the next start; `rpm-ostree cleanup -p` drops a loaded update")
