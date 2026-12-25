"""What root does for a program without a password: TGOS's rule that asks first (KI-266, D-239, E-488), with the base's own rules beside it, and the build's check of the base's rules and .policy files."""
import importlib.util
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from test_audit2_updates import NODE_HARNESS, PLAYER, evaluate, needs_node

REPO = Path(__file__).resolve().parents[1]
RULES = REPO / "image/files/usr/share/polkit-1/rules.d"
BASE = REPO / "evidence/fixes/ask-first/base"          # five of the base's files, as they are in Bazzite 45.20261221
SPICE, LIST, ENTRY = "org.spice-space.lowlevelusbaccess", "org.freedesktop.machine1.register-machine", "org.freedesktop.login1.set-reboot-to-boot-loader-entry"
FIREWALL = [f"org.fedoraproject.FirewallD1.{a}" for a in ("all", "config", "direct", "policies")]
FIRMWARE, UNITS = "org.freedesktop.fwupd.update-internal", "org.freedesktop.systemd1.manage-units"
VERBS = ("stop", "restart", "try-restart", "reload", "reload-or-restart", "kill", "kill-subgroup", "reset-failed", "set-property", "freeze", "thaw", "clean", "cancel", None)
FREE = ("start", "ref")            # `systemctl start --wait`, which the updater app and `ujust update` run, asks for both
FAR, AWAY = {**PLAYER, "local": False}, {**PLAYER, "active": False}
GUEST = {"user": "guest", "active": True, "local": True, "groups": ["guest"]}
NOBODY = {"user": "nobody", "active": False, "local": False, "groups": []}
OPEN = "default (the .policy file decides)"
SIGNED = "org.freedesktop.fwupd.update-internal-trusted"
WAYDROID = [f"org.bazzite.policykit.waydroid.{a}" for a in ("container.start", "container.stop", "container.restart", "fix.controllers")]
WAYDROID_RULES = """polkit.addRule(function(action, subject) {
    if ((%s) &&
         subject.isInGroup("wheel")) {
        return polkit.Result.YES;
    }
});""" % " || ".join(f'action.id == "{a}"' for a in WAYDROID)                      # the base's 30-waydroid.rules


def rules(ours: bool = True) -> dict[str, str]:
    return {f.name: f.read_text() for f in [*BASE.glob("*.rules"), *(RULES.glob("*.rules") if ours else ())]}


def unit(name: str, verb: str | None, who: dict = PLAYER, ours: bool = True) -> str:
    return evaluate(rules(ours), [UNITS], who, {"unit": name, **({"verb": verb} if verb else {})})[UNITS]


@needs_node
def test_the_base_answers_yes():
    """Control: what the files of the base say without TGOS's rule."""
    assert evaluate(rules(False), [FIREWALL[1], FIREWALL[2], FIRMWARE]) == {FIREWALL[1]: "yes", FIREWALL[2]: "yes", FIRMWARE: "yes"}
    assert {unit("uupd.service", verb, NOBODY, False) for verb in (*VERBS, *FREE)} == {"yes"}


@needs_node
@pytest.mark.parametrize("who, asked, device", [(PLAYER, "auth_admin_keep", "auth_admin"), (GUEST, "auth_admin_keep", "auth_admin"), (FAR, "auth_admin", "no"), (AWAY, "auth_admin", "no"), (NOBODY, "auth_admin", "no")],
                         ids=["at the screen", "not an administrator", "over the network", "another session on the screen", "a service"])
def test_the_password_comes_first(who, asked, device):
    """firewalld's and logind's own .policy files keep the password for everybody for a while, those of systemd and machined only for the person at the screen."""
    got = evaluate(rules(), [*FIREWALL, LIST, ENTRY, SPICE], who)
    assert got == {**{a: "auth_admin_keep" for a in (*FIREWALL, ENTRY)}, LIST: asked, SPICE: device}
    for name in ("uupd.service", "uupd-manual.service"):
        assert {verb: unit(name, verb, who) for verb in VERBS} == {verb: asked for verb in VERBS}, name


@needs_node
def test_firmware_without_its_makers_signature():
    """For others than the person at the screen the .policy file is stricter ("no" for a session in the background), and the base's rule says nothing for them."""
    assert [evaluate(rules(), [FIRMWARE], who)[FIRMWARE] for who in (PLAYER, GUEST, FAR, AWAY, NOBODY)] == ["auth_admin_keep", "auth_admin_keep", OPEN, OPEN, OPEN]


@needs_node
def test_what_stays_as_it_was():
    """Starting an update, signed firmware, reading the firewall, other units: TGOS's rule answers nothing."""
    assert {unit(name, verb, who) for name in ("uupd.service", "uupd-manual.service") for verb in FREE for who in (PLAYER, GUEST, NOBODY)} == {"yes"}
    assert {unit(name, verb) for name in ("uupd.timer", "sshd.service", "xuupd.service") for verb in VERBS} == {OPEN}
    for action in ("org.freedesktop.fwupd.update-internal-trusted", "org.fedoraproject.FirewallD1.info", "org.fedoraproject.FirewallD1.config.info", "org.freedesktop.login1.reboot",
                   "org.freedesktop.login1.set-reboot-to-firmware-setup", "org.freedesktop.NetworkManager.network-control"):
        assert evaluate(rules(), [action]) == {action: OPEN}
    assert evaluate(rules(), ["org.projectatomic.rpmostree1.client-management"]) == {"org.projectatomic.rpmostree1.client-management": "yes"}


@needs_node
def test_an_account_without_administrators_rights_is_asked_before_signed_firmware():
    """An administrator's account keeps the .policy file's answer, a yes at the screen, and so does everybody who is not there: "no" or the password."""
    assert [evaluate(rules(), [SIGNED], who)[SIGNED] for who in (PLAYER, GUEST, FAR, AWAY, {**GUEST, "local": False}, {**GUEST, "active": False}, NOBODY)] == [OPEN, "auth_admin_keep", *[OPEN] * 5]


@needs_node
def test_waydroid_starts_without_a_password_for_the_person_at_the_screen_only():
    """Bazzite's waydroid-launcher stops, starts, repairs and stops the container with pkexec, and a menu entry restarts it: the .policy file says yes to that. Others are asked, but for an
    administrator's account: the base's rule for it is read first."""
    files = {**rules(), "30-waydroid.rules": WAYDROID_RULES}
    for who, says in ((GUEST, OPEN), ({**GUEST, "local": False}, "auth_admin"), (NOBODY, "auth_admin"), (PLAYER, "yes"), (FAR, "yes"), (AWAY, "yes")):
        assert evaluate(files, WAYDROID, who) == {a: says for a in WAYDROID}, who
    # The launcher of somebody who has switched to another account since: it repairs and stops what it started, and starts nothing.
    ends = ("container.stop", "fix.controllers")
    assert evaluate(files, WAYDROID, {**GUEST, "active": False}) == {a: OPEN if a.endswith(ends) else "auth_admin" for a in WAYDROID}


@needs_node
@pytest.mark.parametrize("action, program", [("org.tgos.dashboard.run-tgos", "/usr/bin/tgos"), ("org.tgos.mode.switch", "/usr/libexec/tgos/tgos-mode")])
def test_the_window_shows_every_word_of_a_command_of_tgos(action, program):
    """Both questions end with $(command_line). Short plain text gets the question, anything else a no, wherever it stands."""
    def says(line, who=PLAYER):
        return evaluate(rules(), [action], who, {"command_line": line, "program": program})[action]
    for line in (program, program + " general --reboot", program + " attest --verifier https://a.example:8443/x --verifier-key AbC+/9= --challenge 00ff", program + " a 'b' \"c\" [d] ~e #f %20 $g;h|i"):
        assert {says(line, who) for who in (PLAYER, GUEST, FAR, NOBODY)} == {OPEN}, line
    plain = {c for c in range(32, 127) if chr(c) not in "&<>"}
    line, codes = program + " status", (*range(0, 0x180), 0x200B, 0x2028, 0xFEFF)
    asked = [dict(PLAYER, id=action, details={"program": program, "command_line": line[:n] + chr(c) + line[n:]}) for c in codes for n in (0, len(program) // 2, len(line))]
    p = subprocess.run([shutil.which("node"), "-e", NODE_HARNESS], input=json.dumps({"files": rules(), "queries": asked}), capture_output=True, text=True, timeout=60)
    said = json.loads(p.stdout)
    assert {c for n, c in enumerate(codes) if said[3 * n:3 * n + 3] == [OPEN] * 3} == plain and said.count("no") == 3 * (len(codes) - len(plain))
    assert {says(chr(9) + line, who) for who in (PLAYER, GUEST, FAR, NOBODY)} == {"no"}
    assert says(line.ljust(400, "x")) == OPEN and says(line.ljust(401, "x")) == "no"


@needs_node
def test_root_runs_two_commands_of_input_remapper_for_a_password_and_no_other():
    """pkexec tells polkit the whole command line. The first two are the ones that input-remapper's window runs, with `-d` when it was started with it (KI-110, D-277)."""
    def says(line, who=PLAYER, ours=True):
        return evaluate(rules(ours), ["inputremapper"], who, {"command_line": line, "program": line.split(" ")[0]} if line else {})["inputremapper"]
    here = "/usr/bin/input-remapper-control --command "
    for line in (here + "start-reader-service", here + "start-daemon", here + "start-reader-service -d", here.replace("/bin", "/sbin") + "start-daemon", here.replace("/usr", "") + "start-daemon"):
        assert [says(line, who) for who in (PLAYER, GUEST, AWAY, FAR, NOBODY)] == ["auth_admin"] * 3 + ["no"] * 2, line
        assert says(line, ours=False) == OPEN                                         # the .policy file: the password, kept for some minutes
    for line in (here + "autoload", here + "start --device x --preset y", here + "start-reader-service --config-dir /tmp/x", here + "start-daemon -d -d", here + "start-daemonx", "/usr/bin/input-remapper-control --symbol-names",
                 "/usr/bin/input-remapper-control --config-dir /tmp/x --command start-daemon", "/tmp/usr/bin/input-remapper-control --command start-daemon", "/usr/bin/input-remapper-control", None):
        assert [says(line, who) for who in (PLAYER, GUEST, NOBODY)] == ["no"] * 3, line


def test_the_rule_is_one_that_polkitd_can_run():
    """duktape knows ECMAScript 5.1. polkitd leaves out a file that it cannot run, with a line in the journal, and the base's yes would be back."""
    code = re.sub(r"//[^\n]*", "", (RULES / "49-tgos-ask-first.rules").read_text())
    assert not re.search(r"=>|\blet\b|\bconst\b|`|\bclass\b|\.\.\.|\.includes\(|\bfor\b|polkit\.spawn", code) and code.count("polkit.addRule(") == 1


# --- the build's check
@pytest.fixture
def pc():
    spec = importlib.util.spec_from_file_location("polkit_check", REPO / "image/build/polkit-check.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def policy(*actions: tuple[str, str, str]) -> str:
    """A .policy file: (action, "any:inactive:active", the actions that it brings along)."""
    out = "<policyconfig>\n"
    for name, said, brings in actions:
        allow = "".join(f"<allow_{w}>{a}</allow_{w}>" for w, a in zip(("any", "inactive", "active"), said.split(":")) if a)
        out += f'<action id="{name}"><description>x</description><defaults>{allow}</defaults>' + (f'<annotate key="org.freedesktop.policykit.imply">{brings}</annotate>' if brings else "") + "</action>\n"
    return out + "</policyconfig>\n"


@pytest.fixture
def root(tmp_path, pc):
    root = tmp_path / "root"
    d = root / "usr/share/polkit-1/rules.d"
    d.mkdir(parents=True)
    for f in [*RULES.glob("*.rules"), *BASE.glob("*.rules")]:
        shutil.copy(f, d)
        os.chmod(d / f.name, 0o644)
    (d / "50-default.rules").write_text(ADMINS % "wheel")
    (root / "etc/polkit-1/rules.d").mkdir(parents=True)
    (root / "usr/lib/systemd/system").mkdir(parents=True)
    (root / "usr/lib/systemd/system/uupd@.service").write_text("[Service]\n")
    for name in ("uupd.service", "uupd-manual.service"):
        (root / "usr/lib/systemd/system" / name).write_text("[Service]\n")
    actions = root / "usr/share/polkit-1/actions"
    actions.mkdir()
    (actions / "base.policy").write_text(policy((SPICE, ":no:yes", ""), ("org.freedesktop.login1.reboot", "auth_admin_keep:auth_admin_keep:yes", "org.freedesktop.login1.set-wall-message"),
                                                ("org.freedesktop.login1.set-wall-message", "auth_admin_keep:auth_admin_keep:auth_admin_keep", ""), ("org.kde.kinfocenter.dmidecode.systeminformation", ":yes:yes", "")))
    pc.READ_RULES["50-default.rules"] = pc.fingerprint(ADMINS % "wheel")
    return root


R, A, E = "usr/share/polkit-1/rules.d/", "usr/share/polkit-1/actions/", "etc/polkit-1/rules.d/"
ADMINS = 'polkit.addAdminRule(function(action, subject) {\n    return ["unix-group:%s"];   // yes, wheel\n});\n'
YES = "polkit.addRule(function(action, subject) { if (action.id == '%s') { return polkit.Result.YES; } });\n"


@pytest.mark.parametrize("path, text, says", [
    (None, None, []),
    (R + "49-tgos-ask-first.rules", None, ["49-tgos-ask-first.rules is missing or not a file with mode 0644"]),
    (R + "40-other.rules", "// org.fedoraproject.FirewallD1.direct\n", ["40-other.rules names the actions of TGOS's rule and is read before 49-tgos-ask-first.rules"]),
    (R + "40-other.rules", 'if (action.lookup("unit") == "uupd.timer") {}\n', ["40-other.rules names the actions of TGOS's rule"]),
    (R + "60-other.rules", "// org.fedoraproject.FirewallD1.direct\n", []),
    (R + "60-other.rules", YES % "org.example.a", ["60-other.rules answers yes or names administrators, and nobody has read it as it is now"]),
    (R + "60-other.rules", "// see /usr/bin/*\n" + YES % "org.example.a" + "/* the end */\n", ["60-other.rules answers yes"]),
    (R + "60-other.rules", "polkit.log('// yes'); polkit.log('/*');\n", ["60-other.rules answers yes"]),
    (R + "50-default.rules", ADMINS % "users", ["50-default.rules answers yes or names administrators, and nobody has read it"]),
    (R + "60-other.rules", 'if (action.id == "org.freedesktop.systemd1.manage-units" && action.lookup("unit") == "uupd@player.service") {}\n', []),
    (R + "60-other.rules", 'if (action.id == "org.freedesktop.systemd1.manage-units" && action.lookup("unit") == "none@player.service") {}\n', ["60-other.rules decides on none@player.service"]),
    (R + "60-other.rules", "polkit.addRule(function(action, subject) { return 'yes'; });\n", ["60-other.rules answers yes"]),
    (R + "60-other.rules", "// says YES to nothing\n/* YES */ polkit.addRule(function(action, subject) { return polkit.Result.NO; });\n", []),
    (R + "empower.rules", (BASE / "empower.rules").read_text().replace("empower", "wheel"), ["empower.rules answers yes or names administrators, and nobody has read it as it is now"]),
    (R + "empower.rules", "// a new comment\n" + (BASE / "empower.rules").read_text().replace("    ", "\t"), []),
    (E + "empower.rules", (BASE / "empower.rules").read_text(), ["etc/polkit-1/rules.d/empower.rules answers yes or names administrators: a base keeps its rules in"]),
    ("usr/lib/systemd/system/uupd-manual.service", None, ["uupd.rules decides on uupd-manual.service, which the image does not have"]),
    (A + "new.policy", policy(("org.example.a", "no:no:yes", "")), ["org.example.a asks nobody for an administrator's password (active)"]),
    (A + "new.policy", policy(("org.example.a", "no:no:auth_admin_keep", "")), []),
    (A + "new.policy", policy(("org.example.a", "no:no:auth_self_keep", "")), ["org.example.a asks nobody for an administrator's password (self)"]),
    (A + "new.policy", policy((FIREWALL[2], "auth_admin:auth_admin:auth_admin", "org.example.a")), ["org.example.a asks nobody for an administrator's password (active)"]),
    (A + "new.policy", policy(("org.freedesktop.login1.power-off", "yes:auth_admin_keep:yes", "")), ["org.freedesktop.login1.power-off asks nobody for an administrator's password (any)"]),
    (A + "new.policy", policy(("org.freedesktop.login1.power-off", "no:no:yes", "org.example.b\n   org.example.c")), ["org.example.b asks nobody for an administrator's password (active)", "org.example.c asks nobody"]),
    ("etc/polkit-1/actions/new.policy", policy(("org.example.a", ":yes:", "")), ["org.example.a asks nobody for an administrator's password (inactive)"]),
    (A + "org.tgos.new.policy", policy(("org.tgos.new", "auth_admin:auth_admin:auth_admin", "")), []),
    (A + "org.tgos.new.policy", policy(("org.tgos.new", "auth_admin:auth_admin:auth_admin_keep", "")), ["org.tgos.new keeps a yes for the program that asked"]),
    (A + "new.policy", "<policyconfig>", ["usr/share/polkit-1/actions/new.policy cannot be read"]),
], ids=["as it is", "no rule", "a rule before it", "one about the update's timer", "a rule after it", "a new yes", "a new yes between two comments", "a yes between quotes", "other administrators", "a unit from a template", "no template of that name", "a new yes in other words", "a yes in a comment", "an old yes for others", "an old yes with a comment", "an old yes in /etc",
        "no unit of that name", "a new action", "a new action with a password", "with one's own password", "one that a rules file brings along", "an old action for more people", "an action that brings others", "an action in /etc", "an action of TGOS", "one that keeps the yes", "a broken file"])
def test_the_build_stops_at_a_yes_that_nobody_has_read(pc, root, path, text, says):
    if path and text is None:
        (root / path).unlink()
    elif path:
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text)
    found = pc.check(root)
    assert len(found) == len(says) and all(any(s in f for f in found) for s in says), found


def test_the_list_of_what_was_read(pc):
    """Every line is one action and who gets the yes; none stands twice; what TGOS's rule asks for has its own heading."""
    lines = [line for line in pc.ASKS_NOBODY.read_text().splitlines() if line and not line.startswith("#")]
    assert all(re.fullmatch(r"[a-z][\w.-]+( any)?( inactive)?( active)?( self)?", line) and " " in line for line in lines) and len({line.split()[0] for line in lines}) == len(lines) == 167
    asked = pc.ASKS_NOBODY.read_text().split("asks for the password first: 49-tgos-ask-first.rules\n")[1].split("\n\n")[0].splitlines()
    assert sorted(line.split()[0] for line in asked) == sorted([SPICE, LIST, ENTRY, SIGNED, *WAYDROID])
    ours = (RULES / "49-tgos-ask-first.rules").read_text()
    assert all(f'"{a}"' in ours for a in (SPICE, LIST, ENTRY, SIGNED, *WAYDROID)) and not any(f'"{line.split()[0]}"' in ours for line in lines if line not in asked)


def test_who_gets_what_from_tgoss_own_actions(pc, tmp_path):
    """KI-415: a yes to a change of the mode is for one change, and the question says which. pkexec puts the whole command line in the place of $(command_line)."""
    d = tmp_path / A
    d.mkdir(parents=True)
    for f in [*(REPO / "image/files" / A).glob("org.tgos.*.policy"), *(REPO / "packaging").glob("*/org.tgos.*.policy")]:
        shutil.copy(f, d)
    who, bad = pc.answers(tmp_path, set())
    assert bad == [] and {"org.tgos.mode.switch", "org.tgos.dashboard.run-tgos"} < set(who) and {a: w for a, w in who.items() if w} == {"org.tgos.dashboard.trigger": {"active"}}
    mode, = [a for a in pc.ET.parse(d / "org.tgos.mode.policy").getroot().iter("action")]
    assert mode.findtext("message").endswith(": $(command_line)") and [mode.findtext(f"defaults/allow_{w}") for w in pc.WHO[:3]] == ["auth_admin"] * 3


def test_the_files_that_the_check_has_read_are_the_bases(pc):
    assert {f.name: pc.fingerprint(f.read_text()) for f in BASE.glob("*.rules")} == {n: pc.READ_RULES[n] for n in (f.name for f in BASE.glob("*.rules"))}
    assert pc.fingerprint(WAYDROID_RULES) == pc.READ_RULES["30-waydroid.rules"]


@needs_node
def test_the_advice_for_older_versions():
    """KI-266 tells people with 0.1.8 to write a small rules file by hand: run as it is written, before the base's files."""
    row = re.search(r"^\| KI-266 .*$", (REPO / "docs/known-issues.md").read_text(), re.M)[0].replace("\\|", "|")
    line = re.search(r"`printf '%s\\n' '([^']*)' \| sudo tee /etc/polkit-1/rules\.d/(\S+)`", row)
    files = {**rules(False), line[2]: line[1]}
    assert line[2] < "49" and set(evaluate(files, [SPICE, FIREWALL[1], FIREWALL[2], FIRMWARE]).values()) == {"auth_admin"}
    for name in ("uupd.service", "uupd-manual.service"):
        assert [evaluate(files, [UNITS], NOBODY, {"unit": name, "verb": verb})[UNITS] for verb in ("stop", "set-property", *FREE)] == ["auth_admin", "auth_admin", "yes", "yes"]
    assert evaluate(files, [UNITS, FIREWALL[1] + ".info", "org.freedesktop.fwupd.update-internal-trusted"], details={"unit": "sshd.service", "verb": "stop"}) == {
        a: OPEN for a in (UNITS, FIREWALL[1] + ".info", "org.freedesktop.fwupd.update-internal-trusted")}
