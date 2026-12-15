# Planted faults for tgos-disk-health. Run from the repository root with pytest available: python3 evidence/fixes/disk-health/planted-faults.py
import os, shutil, subprocess, sys, tempfile
from pathlib import Path
REPO = Path.cwd()
H = "usr/libexec/tgos/tgos-disk-health"; U = "usr/lib/systemd/system/tgos-disk-health.service"; N = "usr/lib/systemd/user/tgos-disk-health-notify.service"
M = [
 ("bit 2 hides a failing disk", H, "    if exit_status & 0b11:", "    if exit_status & 0b111:"),
 ("passed=false ignored", H, ' or (report.get("smart_status") or {}).get("passed") is False', ""),
 ("bit 4 ignored", H, "    if exit_status & 16:\n        failing = True", "    if False:\n        failing = True"),
 ("counters by id again", H, 'attr.get("name") in COUNTERS', 'attr.get("id") in (5, 197, 198)'),
 ("whole raw value", H, '    m = re.match(r"\\s*(\\d+)", str(raw.get("string") or ""))', '    m = None'),
 ("error log warns", H, "    if exit_status & 32:", "    if exit_status & 96:"),
 ("hang not a warning", H, '        entry["verdict"], entry["reasons"] = "warning", [f"the disk did not answer', '        entry["verdict"], entry["reasons"] = "unknown", [f"the disk did not answer'),
 ("waits for a stuck smartctl", H, "            p.wait(timeout=0.5)", "            p.wait()"),
 ("no deadline", H, "        if left <= 0.5:", "        if False:"),
 ("file only at the end", H, "        doc[\"disks\"][i] = d\n        write_result(doc, path)", "        doc[\"disks\"][i] = d"),
 ("runs without the capability", H, "    if not rawio():", "    if False:"),
 ("serial kept", H, '    entry["model"] = clean(report.get("model_name") or report.get("model_family"))[:80]', '    entry["model"] = clean(report.get("model_name"))[:80]; entry["serial"] = report.get("serial_number")'),
 ("markup passes", H, '    return re.sub(r"[^\\w .,\'()/+:-]", "", str(text or ""), flags=re.A)[:120]', '    return str(text or "")[:120]'),
 ("other start shown", H, 'doc.get("boot_id") != current_boot', 'False'),
 ("unit writes /run/tgos", U, "RuntimeDirectory=tgos-disk-health", "RuntimeDirectory=tgos"),
 ("unit waits for leftovers", U, "\nKillMode=process\n", "\nKillMode=control-group\n"),
 ("unit after tmpfiles", U, "ProtectSystem=strict", "ProtectSystem=strict\nPrivateTmp=yes"),
 ("unit more capabilities", U, "CapabilityBoundingSet=CAP_SYS_RAWIO", "CapabilityBoundingSet=CAP_SYS_RAWIO CAP_SYS_ADMIN"),
 ("sysfs writable", U, "ProtectKernelTunables=yes", "ProtectKernelTunables=no"),
 ("manual start allowed", U, "RefuseManualStart=yes", "RefuseManualStart=no"),
 ("notify reads old place", N, "ConditionPathExists=/run/tgos-disk-health/disk-health.json", "ConditionPathExists=/run/tgos/disk-health.json"),
]
results = []
for name, rel, old, new in M:
    with tempfile.TemporaryDirectory() as t:
        files = Path(t) / "files"; shutil.copytree(REPO / "image/files", files, symlinks=True)
        f = files / rel; text = f.read_text()
        if text.count(old) != 1:
            results.append((name, "PATTERN NOT FOUND")); continue
        f.write_text(text.replace(old, new))
        env = dict(os.environ, TGOS_TEST_IMAGE_FILES=str(files), PYTHONPATH="src", PYTHONDONTWRITEBYTECODE="1")
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/test_disk_health.py"], env=env, capture_output=True, text=True)
        lines = r.stdout.strip().splitlines()
        if not lines:
            sys.exit("pytest did not run: " + r.stderr.strip()[-300:])
        results.append((name, ("CAUGHT " if r.returncode else "MISSED ") + lines[-1]))
for n, r in results: print(f"{n:30} {r}")
print(sum(r.startswith("CAUGHT") for _, r in results), "of", len(results), "caught")
