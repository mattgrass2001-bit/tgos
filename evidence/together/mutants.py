"""Does each test of tests/test_together_*.py notice when the protection it is about is gone? One protection at a time is taken away in a copy of the tree, and the tests named for it run there; they must fail. First they
all run on the unchanged copy. At the end every test that no change made fail is listed. The result is in mutants.txt.

From the repository's root, with the Python that runs the unit tests:  python evidence/together/mutants.py [part of a name ...]        JOBS=2 runs two at a time.
With "by-hand" as the first word it does the same for the tests in by-hand/, which need root with CAP_SYS_ADMIN, polkitd and systemd. With "single" it does it for the nine
files about protections of single programs (E-733)."""
from __future__ import annotations

import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BIN = "image/files/usr/libexec/tgos/"
UPDATES, DOCK, SCREEN, PAD = (BIN + "tgos-" + x for x in ("failed-updates", "devices-while-locked", "screen-open", "controller-activity"))
WIFI = "image/files/usr/lib/NetworkManager/dispatcher.d/pre-up.d/90-tgos-open-wifi"
SRC = "src/tgos/"
CLI, AGENT, SERVICE, CHECKS, HELPER = SRC + "cli.py", SRC + "agent/agent.py", SRC + "verifier/service.py", SRC + "policy/checks.py", SRC + "dashboard/helper.py"
MODEL, SIMPLE, NOTICE, PROBLEMS, LOGS = SRC + "dashboard/model.py", SRC + "dashboard/simple.py", SRC + "dashboard/notice.py", SRC + "problems.py", SRC + "gamelogs.py"
ATTEST_UNIT = "packaging/dashboard/tgos-attest.service"
UNREACHABLE = '        raise VerifierAway(f"verifier unreachable: {exc}") from exc\n'
FAILED = '        print(f"attestation failed: {exc}", file=sys.stderr)\n        return EXIT_ERROR'
SAY = "    notice, _report = say\n"
IN_PLACE = '''    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)'''

# file of the tests: (what is taken away, the file, what stands there, what stands there instead, which tests: pytest's -k)
TAKEN_AWAY = {
    "updates": [
        ("going back does not compare the installation with the approved one", UPDATES, 'entry_of(p["good"]) != good_entry', "False", "two_installations"),
        ("the note names the two versions the wrong way round", UPDATES, '"left": label(left, now) if left else "", "now": label(now, left) if now else ""}', '"left": label(now, left) if now else "", "now": label(left, now) if left else ""}', "came_back_to"),
        ("two builds with one number get one name", UPDATES, "        return f\"{short(d)} (build {digest(d)[7:19] or 'unknown'})\"\n", "        pass\n", "came_back_to"),
        ("no version counts as older", UPDATES, "    return a is not None and b is not None and a < b and address(new or {}) == address(now or {})", "    return False", "restored or internet"),
        ("an offer of an older version counts as a failure here", UPDATES, '    return [e for e in entries if e.get("by") != OLDER]', "    return list(entries)", "restored"),
        ("every update forgets the offer of an older version", UPDATES, "        if new is not None and digest(new) != was:\n            forget_older()", "        forget_older()", "internet"),
        ("an older version is shown as one that failed", UPDATES, 'why = (f"older than', 'why = (f"failed, older than', "three_reasons"),
        ("nobody asks the address before the update", UPDATES, "    return UNWANTED\n", "    return 0\n", "queued"),
        ("the package that an update replaced is not named", UPDATES, '    own = str(info.get("own") or "")\n', '    own = ""\n', "lost_package"),
    ],
    "devices": [
        ("a disk is let in like a keyboard", DOCK, 'ALONE = {"03": "usbhid", "09": "hub"} ', 'ALONE = {"03": "usbhid", "09": "hub", "08": "usb-storage"} ', "dock"),
        ("a device is known by its place and its serial number alone", DOCK, "    return device.name, hashlib.sha256(said).hexdigest(), read", '    return device.name, "", read', "known_dock"),
        ("a device is known at every socket", DOCK, "    return device.name, hashlib", '    return "", hashlib', "known_dock"),
        ("what was let in is remembered by its name alone", DOCK, "        self.passed, self.held, self.plain = self.passed & here,", "        self.passed, self.held, self.plain = {me for me in here if me[0] in {n for n, *_ in self.passed}},", "becomes"),
        ("anybody's lock screen counts", SCREEN, 'pgrep -u "${BASH_REMATCH[2]}" -x', "pgrep -x", "two_people"),
        ("a session in the background counts as the one in front", SCREEN, "LockedHint=no State=active", "LockedHint=(yes|no) State=active", "two_people"),
        ("a controller's activity is not passed on", PAD, "            self.activity()\n", "            pass\n", "play or leaves or by_hand"),
        ("every movement of a stick counts", PAD, "        step = max(1, 2 * abs(fuzz), abs(flat), round((maximum - minimum) * AXIS_SHARE))", "        step = 1", "nobody_touches or configured"),
        ("a call that is owed is never done with", PAD, "        self.pending = False\n        self.last_poke = self.clock()\n", "        self.last_poke = self.clock()\n        self.pending = True\n", "leaves or nobody_touches"),
        ("the program calls without any input", PAD, "            self.step(timeout, select_fn)\n", "            self.step(timeout, select_fn)\n            self.activity()\n", "does_not_run or nobody_touches"),
        ("it asks for the screen to be opened", PAD, "        done = run(command, capture_output=True, text=True, timeout=10)\n", "        done = run(command, capture_output=True, text=True, timeout=10)\n        run([*command[:2], \"call\", \"UnlockSessions\"])\n", "by_hand"),
    ],
    "releases": [
        ("the release goes on with images that no test passed", "lab/release-all.sh", '  [[ -f "$TESTED" && "$(ids)" == "$(cat "$TESTED")" ]] || die', "  true || die", "only_the_build"),
        ("a stage counts for a build that is newer than it", "lab/release_judge.py", "    built = time_of(when.group(1)) if when", '    built = time_of("2000-01-01T00:00:00+00:00") if when', "only_the_build"),
        ("a recorded version can be recorded again", "tools/tested-images.py", "        if doc.get(version, entry) != entry:\n", "        if False:\n", "only_the_build"),
        ("GitHub publishes whatever it built", ".github/scripts/build.sh", '  [[ "$MUST_MATCH" == 1 ]] &&', "  false &&", "github"),
        ("a part of the suite counts as the suite", "lab/release_judge.py", '    j.check("complete suite", ', '    j.check("complete suite", True or ', "judge_counts"),
        ("a lab report says PHYSICAL", "tests/system/securitysuite/report.py", '        "hardware": "VIRTUAL",\n', '        "hardware": "PHYSICAL",\n', "judge_counts"),
        ("the series for a real PC starts in a VM", "lab/suite/physical.py", '    if sh("systemd-detect-virt").stdout.strip() != "none":\n', "    if False:\n", "real_pc"),
        ("the series for a real PC starts with a virtual TPM", "lab/suite/physical.py", '    if before["verdict"] != "met":\n', "    if False:\n", "real_pc"),
    ],
    "status": [
        ("a check asks rpm-ostree", HELPER, "    try:\n        status, rc = runner()\n", '    subprocess.run(["rpm-ostree", "status"])\n    try:\n        status, rc = runner()\n', "nothing_else"),
        ("a check writes into another folder", HELPER, "    try:\n        status, rc = runner()\n", '    Path(tempfile.mkstemp()[1]).unlink()\n    try:\n        status, rc = runner()\n', "nothing_else"),
        ("the result is written in place", HELPER, IN_PLACE, '    tmp, fd = path, os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644)', "ended"),
        ("an attestation of another start is current", MODEL, "        view.same_boot = cur_boot == att_boot\n", "        view.same_boot = True\n", "desktop"),
        ("a check of another start is fresh", MODEL, 'if meta.get("boot_id") and inp.local_boot_id and meta["boot_id"] != inp.local_boot_id:', "if False:", "desktop"),
        ("the notice takes a check of another start", NOTICE, "        if isinstance(data, dict) and of_boot(data) == me:", "        if isinstance(data, dict):", "desktop"),
    ],
    "decisions": [
        ("the challenge of a relying party is not compared", CLI, 'if want_challenge is not None and r.get("relying_party_challenge") != want_challenge:', "if False:", "two_games or relying_party"),
        ("the minimum release is not compared", CLI, "        problem = _release_floor_problem(checks, min_release)\n", "        problem = None\n", "two_games or relying_party"),
        ("the pinned key is not compared", CLI, "    if not verify_result_signature(signed, pinned):\n", "    if not verify_result_signature(signed):\n", "two_games"),
        ("the verifier does not apply its new rule", SERVICE, 'if self.require_physical and trust != "physical":', "if False:", "stricter or middle"),
        ("a result never expires", SERVICE, "    if now > expires:\n", "    if False:\n", "stricter"),
        ("a verifier that is away looks like a check that failed", CLI, FAILED, FAILED.replace("EXIT_ERROR", "1"), "stricter or middle"),
        ("a try that failed removes the saved result", CLI, FAILED, FAILED.replace("        return", "        _latest_path().unlink(missing_ok=True)\n        return"), "stricter or middle"),
        ("what the start measured about the IOMMU decides nothing", CHECKS, "    from .posture import NO_IOMMU\n    by = {", "    return\n    from .posture import NO_IOMMU\n    by = {", "memory_protection"),
        ("a setting that is only requested is called measured", CHECKS, '            basis = "measured+attester-reported"\n        else:\n            basis = "measured+runtime" if hw', '            basis = "measured"\n        else:\n            basis = "measured+runtime" if hw', "memory_protection"),
        ("a PC's own report is enough where its record is missing", CHECKS, 'c.status, c.evidence["measured_state"] = UNKNOWN, "no record"', 'c.evidence["measured_state"] = "no record"', "memory_protection"),
        ("the day after which 0.1.8's own report no longer counts never comes", CHECKS, "if old is not None and not old.in_force(ctx.day()):", "if old is not None:", "memory_protection"),
        ("a record that could not be read counts as good", CHECKS, "    if f.unread:\n", "    if False:\n", "memory_protection"),
        ("a relying party's requirement takes an unknown", CLI, '        if status != "pass":\n', '        if status == "fail":\n', "memory_protection"),
        ("the page leaves out that the PC itself reported it", MODEL, '("mixed-attester", "MEASURED + ATTESTER-REPORTED"', '("measured", "MEASURED"', "memory_protection"),
        ("the simple page is silent about it", SIMPLE, "        elif failed:\n            off", '        elif failed and ids != ("IO-1",):\n            off', "memory_protection"),
    ],
    "networks": [
        ("an open network keeps the usual zone", WIFI, "export LC_ALL=C\n", "export LC_ALL=C\nexit 0\n", "home or firewall"),
        ("the script goes by the network's name", WIFI, 'connection show uuid "$CONNECTION_UUID"', 'connection show id "$CONNECTION_ID"', "home"),
        ("the public zone is written into the saved network's file", WIFI, 'nmcli connection modify --temporary uuid "$CONNECTION_UUID" connection.zone public', 'nmcli connection modify uuid "$CONNECTION_UUID" connection.zone public', "home or firewall"),
        ("a network that is encrypted without a password counts as one with a password", WIFI, "( -z $key || $key == owe )", "-z $key", "shared"),
        ("a cable is public too", WIFI, "[[ $type == 802-11-wireless ]] || exit 0\n", "", "shared"),
        ("the agent does not look at the certificate", AGENT, "_OPENER = urllib.request.build_opener(", "_OPENER = urllib.request.build_opener(urllib.request.HTTPSHandler(context=__import__('ssl')._create_unverified_context()), ", "over_https"),
        ("an answer that is no JSON counts as an empty one", AGENT, '        raise AgentError(f"verifier answer is not usable JSON: {exc}") from exc\n', "        return {}\n", "in_place_of"),
        ("a request that failed is kept for later", AGENT, UNREACHABLE, '        q = latest_path().parent / "to-send.json"\n        q.parent.mkdir(parents=True, exist_ok=True)\n        q.write_text(json.dumps(payload))\n' + UNREACHABLE, "never_sent_later"),
        ("a request that failed is tried again in the background", AGENT, UNREACHABLE, "        if os.fork() == 0:\n            os.setsid()\n            [os.dup2(os.open(os.devnull, os.O_RDWR), n) for n in (0, 1, 2)]\n            for _ in range(20):\n"
         "                __import__('time').sleep(0.1)\n                try:\n                    urllib.request.urlopen(req, timeout=5)\n                    break\n                except OSError:\n                    pass\n            os._exit(0)\n" + UNREACHABLE, "never_sent_later"),
        ("systemd starts a failed attestation again", ATTEST_UNIT, "Type=oneshot\n", "Type=oneshot\nRestart=on-failure\n", "by_itself"),
        ("an attestation starts with the PC", ATTEST_UNIT, "[Service]\n", "[Install]\nWantedBy=multi-user.target\n[Service]\n", "by_itself"),
    ],
    "notices": [
        ("the notice about a crash covers a game", NOTICE, SAY, SAY + "    import dataclasses\n    notice = dataclasses.replace(notice, urgent=True)\n", "crash_names"),
        ("the public report quotes the kernel's log", BIN + "tgos-crash-report", "def save(report: dict, log: list[str], raw: bytes | None) -> None:\n", "def save(report: dict, log: list[str], raw: bytes | None) -> None:\n    report['summary'] += ' ' + (raw or b'').decode('utf-8', 'replace')[-600:]\n", "crash_names"),
        ("the login notice shows a check's details", NOTICE, "({by[cid].title})", "({by[cid].title}; {by[cid].detail})", "no_notice_holds"),
        ("a disk's serial number is in its notice", BIN + "tgos-disk-health", 'clean(report.get("model_name") or report.get("model_family"))', 'clean(f"{report.get(\'model_name\')} {report.get(\'serial_number\')}")', "no_notice_holds"),
        ("another program shows a notice", PROBLEMS, 'FORMAT = "tgos-problem/1"\n', 'FORMAT = "tgos-problem/1"\nTELL = ["notify-send", "x"]\n', "every_program"),
        ("the home directory stays in quoted words", LOGS, 'HOME_IN_PATH.sub("~", QUOTES.sub', '(lambda _a, t: t)("~", QUOTES.sub', "private_field"),
        ("the whole line of a game's log is quoted", LOGS, "quoted(m[0]), int(m[2]))", "quoted(line, 600), int(m[2]))", "private_field"),
        ("a report is written in the folder for temporary files", PROBLEMS, ', dir=folder)     # mode 0600', ')     # mode 0600', "killed or whole"),
        ("everybody may look into the folder of the reports", PROBLEMS, "folder.mkdir(mode=0o700", "folder.mkdir(mode=0o755", "private_field or killed"),
        ("a half-written report is not removed", PROBLEMS, "        os.unlink(tmp)\n", "        pass\n", "whole"),
    ],
    "people": [
        ("the person's own password is enough", "image/files/usr/share/polkit-1/actions/org.tgos.updates.policy", "<allow_active>auth_admin<", "<allow_active>auth_self<", ""),
        ("a person in the background may have the PC measured", "packaging/dashboard/org.tgos.dashboard.policy", "<allow_inactive>no<", "<allow_inactive>yes<", ""),
    ],
}

PEOPLE, REFRESH = "evidence/together/by-hand/test_polkit_people.py", "evidence/together/by-hand/test_refresh_beside_an_update.py"
MODE_POLICY, BACK_POLICY, DASHBOARD_POLICY = "image/files/usr/share/polkit-1/actions/org.tgos.mode.policy", "image/files/usr/share/polkit-1/actions/org.tgos.updates.policy", "packaging/dashboard/org.tgos.dashboard.policy"
TRIGGER, STATUS_UNIT = "packaging/dashboard/tgos-dashboard-trigger", "packaging/dashboard/tgos-status.service"
BY_HAND = {
    PEOPLE: [
        ("the person's own password is enough for the mode", MODE_POLICY, "<allow_active>auth_admin", "<allow_active>auth_self", "stays_with or no_administrator"),
        ("the person's own password is enough for the way back", BACK_POLICY, "<allow_active>auth_admin<", "<allow_active>auth_self<", "no_administrator"),
        ("a person in the background may have the PC measured", DASHBOARD_POLICY, "<allow_inactive>no<", "<allow_inactive>yes<", "measured"),
        ("a rules file is written in a JavaScript that polkitd cannot run", "image/files/usr/share/polkit-1/rules.d/49-tgos-ask-first.rules", "polkit.addRule(function(action, subject) {", "polkit.addRule((action, subject) => {", "rules_files"),
    ],
    REFRESH: [
        ("a check asks rpm-ostree", HELPER, "    try:\n        status, rc = runner()\n", '    subprocess.run(["rpm-ostree", "status"])\n    try:\n        status, rc = runner()\n', "loaded_update"),
        ("the check's unit may write everywhere", STATUS_UNIT, "ProtectSystem=strict\n", "", "grubs_memory"),
        ("a refresh takes the place of the jobs that wait", TRIGGER, '"--job-mode=fail"', '"--job-mode=replace"', "calls_off"),
    ],
}

# Protections of single programs. Before E-733 each of these changes was made, and no test of the repository failed.
HARDENING, SYSCTL, MODE_HELPER = (BIN + "tgos-" + x for x in ("protected-hardening", "protected-sysctl", "mode"))
MODE, SOURCES, BUILD = SRC + "mode.py", SRC + "dashboard/sources.py", "image/build/"
SAME_KEYS = "same_keys = ev.ak_public == sess.ak_public_raw and s.parse_public(ev.ek_public).raw == sess.ek.raw"
CHECKS_DO = "tests/test_build_checks_end_with_1.py"
SINGLE = {
    "tests/test_protected_hardening_says_no.py": [
        ("PID 1 keeps the right, and that is no problem", HARDENING, '[[ $pid1_rawio == no ]] || problems+=("PID 1 still has CAP_SYS_RAWIO in its bounding set (CapBnd $bnd_after)")', ":", "degraded"),
        ("the kernel's helpers keep it", HARDENING, '[[ $umh_rawio == no ]] || problems+=("kernel usermode-helper bounding set still contains CAP_SYS_RAWIO ($umh)")', ":", "degraded"),
        ("a new process gets it", HARDENING, "[[ $st_rawio == no ]] || problems+=", "[[ $st_rawio == no ]] || ignored=", "degraded"),
        ("the self-test's write was accepted", HARDENING, 'refused*"Permission denied"*|skipped*) ;;', 'refused*"Permission denied"*|skipped*|accepted*) ;;', "degraded"),
        ("the self-test has no result", HARDENING, '  *) problems+=("IOMMU type write self-test: ${st_write:-no result}") ;;', "  *) ;;", "degraded"),
        ("systemd did not read the new setting", HARDENING, 'reexec="FAILED"; problems+=("systemctl daemon-reexec failed")', 'reexec="FAILED"', "degraded"),
        ("nobody ever has the right", HARDENING, 'has_rawio() { [[ -n "$1" ]] && (( (16#$1 >> CAP_SYS_RAWIO) & 1 )); }', "has_rawio() { false; }", "degraded"),
        ("a problem is no failure of the unit", HARDENING, 'for p in "${problems[@]}"; do log 3 "$p"; done\nexit 1', 'for p in "${problems[@]}"; do log 3 "$p"; done\nexit 0', "degraded"),
        ("the messages come in the PC's language", HARDENING, "export LC_ALL=C\n", "\n", "control"),
        ("the right is not taken from systemd", HARDENING, '"[Manager]" "CapabilityBoundingSet=~CAP_SYS_RAWIO"', '"[Manager]"', "control"),
        ("a word that begins like the mode's counts", HARDENING, r"tgos\.mode=protected([[:space:]]|$)", r"tgos\.mode=protected", "another_start"),
        ("the setting for terminals stays", HARDENING, "sysctl -q -w dev.tty.ldisc_autoload=0", "true", "control"),
        ("an answer that an earlier self-test left counts for this one", HARDENING, 'rm -f "$SELFTEST_OUT"\n', "", "degraded"),
        ("helpers whose rights cannot be read count as without them", HARDENING, "umh_rawio=unknown\n", "umh_rawio=no\n", "degraded"),
        ("the self-test calls an accepted write refused", HARDENING, 'then res="accepted group=${g##*/}"', 'then res="refused group=${g##*/} error=Permission denied"', "self_test"),
        ("the self-test always says that the right is gone", HARDENING, 'echo "capbnd=$(capbnd self)"', 'echo "capbnd=0000000000000000"', "self_test"),
        ("the self-test writes to a group without a driver", HARDENING, '[[ -e "$d/driver" ]] || bound=0', ":", "self_test"),
    ],
    "tests/test_protected_sysctl_says_no.py": [
        ("a value that is not in force counts as in force", SYSCTL, 'return "error" not in item and same_value(item.get("after", ""), item["measured"])', 'return "error" not in item', "does_not_keep"),
        ("a file of another file system is taken", SYSCTL, "if resolved.stat().st_dev != root.stat().st_dev:", "if False:", "file_system"),
    ],
    "tests/test_pm2_a_value_nobody_reports.py": [("a value that nobody reports is in force", CHECKS, "        if not haves or bad:", "        if bad:", "")],
    "tests/test_verifier_one_session_one_result.py": [
        ("the second look at a session lets everything through", SERVICE, "            if self.sessions.get(sid) is not sess or sess.used or _uptime() - sess.created > SESSION_TTL:", "            if False:", "twice"),
        ("another endorsement key is taken", SERVICE, SAME_KEYS, SAME_KEYS.split(" and ")[0], "endorsement"),
    ],
    "tests/test_failed_updates_no_means_no.py": [
        ("bootc says that nothing is locked, and that counts as locked", UPDATES, 'return now["finalization-locked"] is True', "return True", "does_not_see"),
        ("without an answer the lock counts as held", UPDATES, "        return LOCKED.exists()  ", "        return True  ", "cannot_be_asked"),
        ("a note about one version is one about each", UPDATES, 'unknown = note["digest"] == "" and note.get("was")', 'unknown = note.get("was")', "another_one"),
        ("the other updater's note is always cleared", UPDATES, 'if f.read_text().split("\\n", 1)[0].strip() == gone:', "if True:", "clears"),
        ("what greenboot noted stays like a person's choice", UPDATES, 'elif mine is not None and mine.get("by") == "user" and gap:', "elif mine is not None and gap:", "healthy"),
        ("a version that nobody left counts as left", UPDATES, 'mine = any(e["digest"] == digest(bad) and e.get("by") == "user" for e in entries)', 'mine = any(e.get("by") == "user" for e in entries)', "already_done"),
    ],
    "tests/test_mode_helper_grammar.py": [
        ("the words behind the mode are dropped", MODE_HELPER, "    return mode_main(argv)\n", "    return mode_main(actions)\n", "control"),
        ("the root helper takes any option", MODE_HELPER, " or any(f not in ALLOWED_FLAGS for f in flags)", "", "refused"),
        ("the root helper takes any word", MODE_HELPER, " or any(a not in ALLOWED_ACTIONS for a in actions)", "", "refused"),
        ("the root helper takes two words", MODE_HELPER, "len(actions) > 1 or ", "", "refused"),
        ("the root helper takes a folder to write to", MODE_HELPER, 'ALLOWED_FLAGS = {"--reboot", "--json"}', 'ALLOWED_FLAGS = {"--reboot", "--json", "--boot", "--sysroot", "--boot-sync"}', "refused"),
    ],
    "tests/test_mode_switch_that_was_not_written.py": [
        ("a failed write is passed over", MODE, "            pass\n        raise\n    dfd", "            pass\n    dfd", "not_written"),
        ("half a file stays", MODE, "            os.unlink(tmp)\n        except FileNotFoundError", "            pass\n        except FileNotFoundError", "not_written"),
        ("another system's choice is taken back", MODE, 'if env.get("next_entry", "").startswith(be.ENTRY_ID_PREFIX):', 'if "next_entry" in env:', "own_choice"),
    ],
    "tests/test_dashboard_never_better_than_measured.py": [
        ("green although a check is missing", MODEL, 'if st == "pass" and (undetermined or not_eval):', 'if st == "pass" and undetermined:', "every_check"),
        ("green although a check is unknown", MODEL, 'if st == "pass" and (undetermined or not_eval):', 'if st == "pass" and not_eval:', "every_check"),
        ("the hypervisor that root saw does not count beside an unknown", MODEL, '        if what not in ("", "unknown", "none"):          # the local root helper saw', "        if False:          # the local root helper saw", "virtual_machine"),
        ("the hypervisor that root saw does not count", MODEL, '    if what != "none":\n        return PlatformView(True, what', "    if False:\n        return PlatformView(True, what", "virtual_machine"),
        ("a tile of two checks is green with one", MODEL, "        if missing:\n            text += ", "        if False:\n            text += ", "tile"),
        ("a snapshot without a time is fresh", MODEL, "elif gen is None and inp.status is not None:", "elif False:", "does_not_say_when"),
        ("the start's number never arrives", SOURCES, 'return Path("/proc/sys/kernel/random/boot_id").read_text().strip() or None', "return None", "boot_id"),
        ("a refused record is passed over", SOURCES, "if run_err or run_refusal:", "if run_err:", "refused_record"),
        ("an attestation that is not current counts", MODEL, "        if att.usable and att.current:", "        if att.usable:", "not_current"),
        ("any state with a physical TPM is MET", MODEL, '    elif view.state == "met" and trust == "physical" and view.platform_virtual is not True:', '    elif trust == "physical" and view.platform_virtual is not True:', "not_met"),
        ("a result of another format is read", MODEL, '    if r.get("format") != RESULT_FORMAT:', "    if False:", "another_format"),
    ],
    CHECKS_DO: [
        *((f"{c}-check finds something and ends with 0", f"{BUILD}{c}-check.py", f"return 1 if {v} else 0", "return 0", "with_1") for c, v in (("dbus", "bad"), ("rollback", "found"), ("udev", "bad"))),
        ("the build goes on after a finding", BUILD + "build.sh", 'python3 "$CTX/image/build/rollback-check.py"\n', 'python3 "$CTX/image/build/rollback-check.py" || true\n', "build_ends"),
    ],
}


def where(name: str) -> str:
    return name if "/" in name else f"tests/test_together_{name}.py"


def tests(tree: Path, name: str, only: str) -> tuple[set[str], set[str], str]:
    """The tests that ran and those that failed, by function, and pytest's last line."""
    with tempfile.TemporaryDirectory(prefix="tm-", dir="/tmp") as base:                 # short: a TPM's socket has at most 107 characters
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-rA", "--tb=no", "-p", "no:cacheprovider", f"--basetemp={base}/t", where(name), *(["-k", only] if only else [])], cwd=tree,
                           env={**os.environ, "PYTHONPATH": str(tree / "src"), "PYTHONDONTWRITEBYTECODE": "1"}, capture_output=True, text=True, timeout=900)
    said = re.findall(r"^(PASSED|FAILED|ERROR) \S+?::(\w+)", r.stdout, re.M)
    assert said and not any(how == "ERROR" for how, _ in said), r.stdout[-1500:] + r.stderr[-1500:]
    return {t for _, t in said}, {t for how, t in said if how == "FAILED"}, r.stdout.strip().splitlines()[-1]


def main(want: list[str]) -> int:
    jobs, trees = int(os.environ.get("JOBS", "1")), queue.Queue()
    more = {"by-hand": BY_HAND, "single": SINGLE}.get(want[0] if want else "")
    groups, want = (TAKEN_AWAY, want) if more is None else (more, want[1:])
    with tempfile.TemporaryDirectory(prefix="mutants-") as room, ThreadPoolExecutor(jobs) as pool:
        files = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", ":!evidence"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\0")
        for n in range(jobs):
            tree = Path(room, str(n))
            for f in filter(None, files):
                (tree / f).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(ROOT / f, tree / f, follow_symlinks=False)
            (tree / "evidence").mkdir()
            for d in (ROOT / "evidence").iterdir():                                     # large, and only read; but by-hand/ finds the tree by its own place
                shutil.copytree(d, tree / "evidence/together") if d.name == "together" else (tree / "evidence" / d.name).symlink_to(d)
            trees.put(tree)

        def one(name, what="", file="", old="", new="", only=""):
            tree = trees.get()
            try:
                if not file:
                    return tests(tree, name, "")
                good = (tree / file).read_text()
                assert good.count(old) == 1, (what, good.count(old))
                (tree / file).write_text(good.replace(old, new))
                try:
                    return tests(tree, name, only)
                finally:
                    (tree / file).write_text(good)
            finally:
                trees.put(tree)
        chosen = {name: [c for c in cases if not want or any(w in c[0] for w in want)] for name, cases in groups.items()}
        whole = {name: pool.submit(one, name) for name in chosen if not want}
        runs = {name: [(c[0], pool.submit(one, name, *c)) for c in cases] for name, cases in chosen.items() if cases}
        bad, all_tests, noticed = 0, set(), set()
        for name, cases in runs.items():
            print(where(name), flush=True)
            if name in whole:
                ran, failed, last = whole[name].result()
                all_tests |= ran
                bad += bool(failed)
                print(f"  unchanged: {re.sub(r' in .*', '', last)}", flush=True)
            for what, run in cases:
                ran, failed, last = run.result()
                noticed |= failed
                bad += not failed
                print(f"  {'noticed ' if failed else 'NOT SEEN'}  {what}: {', '.join(sorted(failed))}", flush=True)
        if not want:
            print("tests that nothing made fail: " + (", ".join(sorted(all_tests - noticed)) or "none"))
    return 1 if bad or all_tests - noticed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
