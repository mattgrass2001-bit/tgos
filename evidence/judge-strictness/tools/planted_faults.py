#!/usr/bin/env python3
"""Planted faults for E-640 to E-644 (D-330 to D-332): each one is put into the code, and the tests must fail on it.

    python3 evidence/judge-strictness/tools/planted_faults.py CHECKOUT [words of a name...]

CHECKOUT stays as it is: four copies of it are changed in turn."""
import os
import queue
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

WORKERS = 4
ROOT = Path(sys.argv[1]).resolve()
C, B, I, M, R, L = (f"src/tgos/policy/{n}.py" for n in ("checks", "bootfiles", "initramfs", "measured", "refusal", "cmdline"))
TB, TR, WG, SV = "tools/bootfiles.py", "tools/refvalues.py", "src/tgos/whygame.py", "src/tgos/dashboard/simple.py"
UNMARKED = '        return Check("K-10", title, UNKNOWN, "measured", ("General mode: " if general else "") + "The measured command "'
FAULTS = [
    # --- D-330
    ("a start without the mark is n/a again", C, UNMARKED, UNMARKED.replace("UNKNOWN", "NA")),
    ("a start without the mark passes", C, UNMARKED, UNMARKED.replace("UNKNOWN", "PASS")),
    ("a start without a measured line is n/a again", C, 'return Check("K-10", title, UNKNOWN, "measured", "No measured kernel', 'return Check("K-10", title, NA, "measured", "No measured kernel'),
    ("General mode gets the other advice", C, 'REMEDIATION["no_mark_general"] if general else REMEDIATION["no_mark"], req', 'REMEDIATION["no_mark"], req'),
    ("every value of tgos.mode is General mode", C, 'general = cmd.last("tgos.mode") == "general"\n        return Check("K-10"', 'general = bool(cmd.last("tgos.mode"))\n        return Check("K-10"'),
    ("General mode shows the start files as unclear", SV, "    if i in c.open:\n        return c.mode", "    if False:\n        return c.mode"),
    # --- D-331: the mark of the initrd
    ("K-13 wants pins_deployment again", C, 'and not (state and matched.get("records_state") is True)', ""),
    ("K-11 takes records_state", C, 'and not (state and matched.get("records_state") is True)', 'and not (matched.get("records_state") is True)'),
    ("K-13 needs no mark at all", C, 'and not (state and matched.get("records_state") is True)', "and not state"),
    ("a list that says yes in a word counts", B, "    if not isinstance(records, bool):\n", "    if False:\n"),
    ("the list's mark is not read", B, 'records = raw.get("records_state", False)', "records = False"),
    ("a missing mark is a yes", B, 'raw.get("records_state", False)', 'raw.get("records_state", True)'),
    ("a day beside a record is accepted", B, "if refusal is not None and (records or pins):", "if False:"),
    ("a day beside pins_deployment is accepted", B, "if refusal is not None and (records or pins):", "if refusal is not None and records:"),
    ("the build does not say what its initrd records", B, 'initramfs.file_records_state(Path(root) / "usr/lib/modules" / b["kernel_version"] / "initramfs.img")', "False"),
    ("a comment is a program", I, "rb'^[^#]*\"tgos-posture", "rb'^.*\"tgos-posture"),
    ("version 1 of the word is enough", I, "v(?:[2-9]|", "v(?:[1-9]|"),
    ("version 10 is not read", I, "|[1-9][0-9]);", ");"),
    ("a program that nothing starts counts", I, '            and _start_link_problem(entries, "initrd.target", f"{_MEASURE}.service") is None)', "            )"),
    ("the list may contradict itself", TB, "if said.setdefault((e.vmlinuz_sha256, e.initrd_sha256), facts) != facts:", "if False:"),
    # --- D-331: what counts
    ("the report counts without a record", C, 'c.status, c.evidence["measured_state"] = UNKNOWN, "no record"', 'c.evidence["measured_state"] = "no record"'),
    ("the PC's own status needs a record too", C, 'if c is None or c.status != PASS or c.basis != "measured+attester-reported":', "if c is None or c.status != PASS:"),
    ("only the IOMMU needs a record", C, '"no_group"), "K-5": ("lsm",)}', '"no_group")}'),
    ("only the BPF LSM needs a record", C, 'REPORTED_STATES = {"IO-1": ("iommus", "groups", "group_types_known", "group_types_locked", "no_group"), "K-5"', 'REPORTED_STATES = {"K-5"'),
    ("a record without the IOMMU's fields is enough", C, "        if not any(facts.get(k) is None or", "        if record or not any(facts.get(k) is None or"),
    ("groups whose kind could change are enough", C, '"group_types_locked", ', ""),
    ("a record with an open point is no record", C, "        if not any(facts.get(k) is None or", "        if False and not any(facts.get(k) is None or"),
    ("the older versions are refused at once", C, "        if old is not None and not old.in_force(ctx.day()):", "        if False:"),
    ("the older versions are believed for ever", C, "        if old is not None and not old.in_force(ctx.day()):", "        if old is not None:"),
    ("an entry that says nothing is believed", C, "        if old is not None and not old.in_force(ctx.day()):", "        if not records and (old is None or not old.in_force(ctx.day())):"),
    ("the day is not told before it comes", C, '            c.detail += (f" From {old.first_day} on this report', '            _ = (f" From {old.first_day} on this report'),
    ("a line that lets the firmware add units is believed", C, "    if not systemd_reads_protected(cmd, NO_IMPORT_WORD):", "    if False:"),
    ("that line gets the advice to update", C, '"no_import_word" if IMPORTS_UNITS in problems else "no_record"', '"no_record"'),
    ("groups of an unknown type are left to the report", C, '"group_types_known", ', ""),
    ("every type of a group is known", "src/tgos/policy/posture.py", 'all(k in SAFE_GROUPS + LAZY_GROUPS + ("identity",) for k, n in p.groups.items() if n)', "True"),
    ("devices that could not be read are left to the report", C, '"group_types_locked", "no_group")', '"group_types_locked")'),
    ("an open point is not named", C, "leaves open: {why}. There", "is there. There"),
    ("the day of an entry is not read", C, "old = refusal.parse_refusal(matched.get(\"report_refusal\"))", "old = None"),
    # --- refusal.py
    ("a day may be earlier than 30 days", R, "    if (first - since).days < GRACE_DAYS:", "    if (first - since).days < 0:"),
    ("29 days are enough", R, "    if (first - since).days < GRACE_DAYS:", "    if (first - since).days < GRACE_DAYS - 1:"),
    ("the first day itself is still free", R, "return day >= self.first_day", "return day > self.first_day"),
    ("a refusal with a missing field is read", R, "set(raw) != set(FIELDS)", "not set(raw) & set(FIELDS)"),
    ("the judge's day is not the clock's", C, "return self.today if self.today is not None else refusal.utc_today()", "return self.today or _dt.date(2026, 1, 1)"),
    # --- D-332
    ("K-1 ignores the refusal", C, "        if old_grub is not None and old_grub.in_force(ctx.day()):          # D-332", "        if False:          # D-332"),
    ("K-1 refuses before the day", C, "        if old_grub is not None and old_grub.in_force(ctx.day()):          # D-332", "        if old_grub is not None:          # D-332"),
    ("the refused GRUB gets the wrong advice", C, "grub_update_remedy(k1_path.grub, mb) if only_old_grub else next(", "next("),
    ("SB-5 does not name the day", C, '        when = f"Since {later.first_day} K-1 refuses" if later.in_force(day) else f"From {later.first_day} on K-1 will refuse"', '        when = "Some day K-1 refuses"'),
    ("a refusal without missing fixes is accepted", M, "if refused is not None and not flaws:", "if False:"),
    ("the latest day of several lists counts", M, "refused = min((r for r", "refused = max((r for r"),
    ("another list's day is ignored", M, "or refused != first.refusal:", "or False:"),
    ("the day is lost when an entry is written again", TR, 'entry.update({"refusal": e["refusal"]} if e.get("refusal") else {})', "pass"),
    ("the tool refuses builds that lack nothing", TR, 'else e.get("lacks_fixes"))]', "else True)]"),
    ("tgos why blames the kernel's signature", WG, 'return OLD_LOADER if i == "K-1" and', "return OLD_LOADER if False and"),
    # --- K-6
    ("vsyscall=emulate is accepted", L, '"vsyscall": (_is("emulate"),', '"vsyscall": (_is("nothing"),'),
    ("vsyscall=xonly counts too", L, '"vsyscall": (_is("emulate"),', '"vsyscall": (_is("emulate", "xonly"),'),
]
TESTS = [f"tests/{n}.py" for n in ("test_start_without_mark", "test_own_report", "test_refusal_dates", "test_measured_state", "test_own_initramfs", "test_boot_files",
                                   "test_bootfiles_own_layers", "test_deployment_pin", "test_grub_fixes", "test_verdict_r4", "test_dashboard_simple", "test_why_game")]
ONLY = sys.argv[2:]
FAULTS = [f for f in FAULTS if not ONLY or any(w in f[0] for w in ONLY)]


def run(fault, root):
    name, rel, old, new = fault
    path = root / rel
    text = path.read_text()
    assert text.count(old) == 1, f"{name}: the text to change must occur once in {rel}, not {text.count(old)} times"
    path.write_text(text.replace(old, new, 1))
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", *TESTS], cwd=root, capture_output=True, text=True, timeout=900,
                           env={"PYTHONPATH": "src", "PYTHONDONTWRITEBYTECODE": "1", "PATH": os.environ["PATH"]})
    finally:
        path.write_text(text)
    first = [line for line in r.stdout.splitlines() if line.startswith(("FAILED", "ERROR"))][:1]
    if old == new:
        assert r.returncode == 0, f"the tests must pass without a fault: {r.stdout[-600:]}"
        return True, "PASSES: " + name + "  " + r.stdout.splitlines()[-1]
    ok = r.returncode == 1 and bool(first) and first[0].startswith("FAILED")          # anything else is a fault of this tool
    return ok, f"{'CAUGHT' if ok else 'MISSED'}: {name}  {first[0][:150] if first else r.stdout[-300:]}"


with tempfile.TemporaryDirectory() as tmp:
    free = queue.Queue()
    for n in range(WORKERS):
        copy = Path(tmp) / str(n)
        for part in ("src", "tests", "image", "data", "lab", "tools", "bench", "release", ".github"):
            shutil.copytree(ROOT / part, copy / part, symlinks=True, ignore=shutil.ignore_patterns("__pycache__"))
        for rest in ROOT.iterdir():                                    # read only
            if not (copy / rest.name).exists() and rest.name != ".git":
                (copy / rest.name).symlink_to(rest)
        free.put(copy)

    def one_fault(fault):
        root = free.get()
        try:
            return run(fault, root)
        finally:
            free.put(root)

    print(one_fault(("the code as it is", C, UNMARKED, UNMARKED))[1], flush=True)
    with ThreadPoolExecutor(WORKERS) as pool:
        results = []
        for ok, line in pool.map(one_fault, FAULTS):
            results.append(ok)
            print(line, flush=True)
print(f"{sum(results)}/{len(FAULTS)} planted faults caught")
sys.exit(not all(results))
