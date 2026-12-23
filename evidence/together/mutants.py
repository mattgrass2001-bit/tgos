"""Does each test of tests/test_together_*.py notice when the protection it is about is gone? One protection at a time is taken away in a copy of the tree, and the tests named for it run there; they must fail. First they
all run on the unchanged copy. At the end every test that no change made fail is listed. The result is in mutants.txt.

From the repository's root, with the Python that runs the unit tests:  python evidence/together/mutants.py [part of a name ...]        JOBS=2 runs two at a time.
With "by-hand" as the first word it does the same for the tests in by-hand/, which need root with CAP_SYS_ADMIN, polkitd and systemd."""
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
UNREACHABLE = '        raise AgentError(f"verifier unreachable: {exc}") from exc\n'
FAILED = '        print(f"attestation failed: {exc}", file=sys.stderr)\n        return EXIT_ERROR'
SAY = "    notice, _report = say\n"
IN_PLACE = '''    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)'''

# file of the tests: (what is taken away, the file, what stands there, what stands there instead, which tests: pytest's -k)
TAKEN_AWAY = {
    "updates": [
        ("going back does not compare the installation with the approved one", UPDATES, ' or p["good"].get("checksum") != good_checksum:', ":", "two_installations"),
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
        ("a stage counts for a build that is newer than it", "lab/release_judge.py", "        if t is None or t <= built:\n", "        if t is None:\n", "only_the_build"),
        ("a recorded version can be recorded again", "tools/tested-images.py", "        if doc.get(version, entry) != entry:\n", "        if False:\n", "only_the_build"),
        ("GitHub publishes whatever it built", ".github/scripts/build.sh", '  [[ "$MUST_MATCH" == 1 ]] &&', "  false &&", "github"),
        ("a part of the suite counts as the suite", "lab/release_judge.py", '    j.check("complete suite", len(tests) >= min_total,', '    j.check("complete suite", True,', "judge_counts"),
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
        ("the public zone is written into the saved network", WIFI, 'nmcli --wait 10 device modify "$1" connection.zone public', 'nmcli connection modify uuid "$CONNECTION_UUID" connection.zone public', "home or firewall"),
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
        ("a report is written in the folder for temporary files", PROBLEMS, 'tempfile.mkstemp(prefix=".new-", dir=folder)', 'tempfile.mkstemp(prefix=".new-")', "killed or whole"),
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
    groups, want = (BY_HAND, want[1:]) if want[:1] == ["by-hand"] else (TAKEN_AWAY, want)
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
