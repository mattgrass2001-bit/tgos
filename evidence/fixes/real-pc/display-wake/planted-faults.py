# Planted faults for the display-wake fix. Run from the repository root with pytest available: python3 evidence/fixes/real-pc/display-wake/planted-faults.py
import shutil, subprocess, sys, tempfile, os
from pathlib import Path
REPO = Path.cwd()
H = "usr/libexec/tgos/tgos-gpu-runtime-pm"; R = "usr/lib/udev/rules.d/70-tgos-amdgpu-atpx.rules"
M = [
 ("portable check dropped", H, "    if reason := portable(root):", "    if reason := None:"),
 ("pm_profile ignored", H, 'profile = number(root / "sys/firmware/acpi/pm_profile")', "profile = None"),
 ("laptop chassis 9 missing", H, '9: "laptop", ', ""),
 ("system battery ignored", H, 'if read(supply / "type") == "Battery" and read(supply / "scope") != "Device":', "if False:"),
 ("a device's battery counts", H, ' and read(supply / "scope") != "Device":', ":"),
 ("BACO taken as ATPX", H, 'if way == "ATPX":', 'if way in ("ATPX", "BACO"):'),
 ("forced taken as automatic", H, 'way = "forced " + (m["forced"] or m["fallback"]).upper()', 'way = (m["forced"] or m["fallback"]).upper()'),
 ("external line unread", H, 'r"|(?P<external>Runtime PM disabled for externally attached device)"', 'r"|(?P<external>XX)"'),
 ("first line wins", H, 'if not m or m["slot"] != slot:', 'if not m or m["slot"] != slot or way is not None:'),
 ("slot not compared", H, 'if not m or m["slot"] != slot:', "if not m:"),
 ("kernel line not anchored", H, 'CHOICE = re.compile(r"^amdgpu', 'CHOICE = re.compile(r"amdgpu'),
 ("[drm] prefix unread", H, r'(?:\[drm\] )?', ""),
 ("BAMACO fallback unparsed", H, r'|Requested mode BAMACO not available,\s*fallback to use (?P<fallback>BACO)"', '|Requested mode XX(?P<fallback>BACO)"'),
 ("driver-wide ATPX line ignored", H, "    said = atpx_in_log(messages or [])", "    said = None"),
 ("hybrid ATPX taken as PX", H, "return None if found is None else not hybrid", "return found"),
 ("driver not checked", H, 'os.path.basename(os.readlink(driver)) != "amdgpu"', "False"),
 ("removable card counted", H, '    if read(device / "removable") == "removable":', "    if False:"),
 ("any 0x03 class counted", H, "if cls and cls.lower() in DISPLAY_CLASSES:", 'if cls and cls.lower().startswith("0x03"):'),
 ("display count ignored", H, "if len(displays) != 2:", "if False:"),
 ("unreadable tables -> no", H, "return False if read_any else None", "return False"),
 ("dynamic tables skipped", H, 'TABLES = ("sys/firmware/acpi/tables", "sys/firmware/acpi/tables/dynamic")', 'TABLES = ("sys/firmware/acpi/tables",)'),
 ("any table counts", H, 'if not (table.name.startswith("DSDT") or table.name.startswith("SSDT")) or not table.is_file():', "if not table.is_file():"),
 ("unreadable log taken as empty", H, "    except OSError:\n        return None", "    except OSError:\n        return out"),
 ("EPIPE stops reading", H, "                continue                                                 # the record", "                break                                                 # the record"),
 ("powered-down card woken", H, "    if state in LOST:", "    if False:"),
 ("wrong exit code", H, "return 0 if keep else 1", "return 1 if keep else 0"),
 ("rule: bind only", R, 'ACTION=="add|bind"', 'ACTION=="bind"'),
 ("rule: auto", R, 'ATTR{power/control}="on"', 'ATTR{power/control}="auto"'),
 ("rule: any driver", R, 'DRIVER=="amdgpu", ', ""),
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
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/test_gpu_runtime_pm.py"], env=env, capture_output=True, text=True)
        lines = r.stdout.strip().splitlines()
        if not lines:
            sys.exit("pytest did not run: " + r.stderr.strip()[-300:])
        last = lines[-1]
        results.append((name, ("CAUGHT " if r.returncode else "MISSED ") + last))
for n, r in results: print(f"{n:28} {r}")
print(sum(r.startswith("CAUGHT") for _, r in results), "of", len(results), "caught")
