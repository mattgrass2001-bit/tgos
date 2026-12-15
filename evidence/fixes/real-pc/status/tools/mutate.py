"""One condition of the new code removed or twisted at a time, in a copy of the tree: which test notices? usage: mutate.py TREE SCRATCH"""
import os, shutil, subprocess, sys
from pathlib import Path
tree, scratch = Path(sys.argv[1]), Path(sys.argv[2])
H, M, U = "src/tgos/dashboard/helper.py", "src/tgos/policy/measured.py", "packaging/dashboard/tgos-status.service"
T = {H: ["tests/test_dashboard_helper.py"], M: ["tests/test_certificate_reading.py"], U: ["tests/test_dashboard_packaging.py"]}
MUT = [
 (H, "does not wait at all", "    while left and time.monotonic() - began < WAIT_LIMIT:\n", "    while False:\n"),
 (H, "asks systemd although nothing is left", "    if not left or not _just_started():\n", "    if not _just_started() or not left:\n"),
 (H, "no time limit", "time.monotonic() - began < WAIT_LIMIT:", "True:"),
 (H, "the boot id is not compared", "doc.get(\"boot_id\") != boot_id or ", ""),
 (H, "waits although the hardening failed", " or doc.get(\"result\") != \"ok\":", ":"),
 (H, "waits at any time", " or not _just_started():", ":"),
 (H, "only the uptime counts", "    p = subprocess.run([\"systemctl\", \"is-system-running\"], capture_output=True, text=True, timeout=10)\n    return p.stdout.strip() in (\"initializing\", \"starting\")\n", "    return False\n"),
 (H, "only systemd's state counts", "    if time.clock_gettime(time.CLOCK_BOOTTIME) < JUST_STARTED:\n        return True\n", ""),
 (H, "the early start does not count", "in (\"initializing\", \"starting\")", "in (\"starting\",)"),
 (H, "every state but running counts as the start", "in (\"initializing\", \"starting\")", "!= \"running\""),
 (H, "systemctl may take any time", ", text=True, timeout=10)\n    return p.stdout.strip() in", ", text=True)\n    return p.stdout.strip() in"),
 (H, "three minutes become one", "JUST_STARTED = 180 ", "JUST_STARTED = 60 "),
 (H, "three minutes become ten", "JUST_STARTED = 180 ", "JUST_STARTED = 600 "),
 (H, "the pid alone identifies a process", "    return {(h[\"pid\"], h[\"starttime\"]) for h in counted or []} & set(holders)\n", "    return {a for a in holders if a[0] in {h[\"pid\"] for h in counted or []}}\n"),
 (H, "PM-2's scan is not asked", "    return {(h[\"pid\"], h[\"starttime\"]) for h in counted or []} & set(holders)\n", "    return {a for a in holders if collectors._starttime(collectors._read(f\"/proc/{a[0]}/stat\") or \"\") == a[1]}\n"),
 (H, "a zombie counts as gone", "    return {(h[\"pid\"], h[\"starttime\"]) for h in counted or []} & set(holders)\n", "    return {(h[\"pid\"], h[\"starttime\"]) for h in counted or [] if \") Z \" not in (collectors._read(f\"/proc/{h['pid']}/stat\") or \"\")} & set(holders)\n"),
 (H, "waits for every process that PM-2 counts", "for h in counted or []} & set(holders)\n", "for h in counted or []}\n"),
 (H, "a failed scan raises", "for h in counted or []}", "for h in counted}"),
 (H, "the list may be anything", "for h in listed if isinstance(listed, list) else []:", "for h in listed:"),
 (H, "a record may be anything", "if isinstance(h, dict) and type(h.get(\"pid\"))", "if type(h.get(\"pid\"))"),
 (H, "a pid may be anything", "type(h.get(\"pid\")) is int and ", ""),
 (H, "a start time may be anything", " and type(h.get(\"starttime\")) is int:", ":"),
 (H, "the name is printed as it is", "re.sub(r\"[^ -~]\", \"?\", str(h.get(\"comm\")))[:16]", "str(h.get(\"comm\"))"),
 (H, "looks at every process although nothing is recorded", "still_counted(recorded) if recorded else set()", "still_counted(recorded)"),
 (H, "a fault in the wait is not caught", "    except Exception as exc:  # noqa: BLE001 - the wait is a courtesy", "    except ZeroDivisionError as exc:  # noqa: BLE001 - the wait is a courtesy"),
 (H, "giving up is not mentioned", " if left else \"\"))\n\n\ndef cmd_status", " if False else \"\"))\n\n\ndef cmd_status"),
 (H, "the wait is not mentioned", "    if waited:\n        print(waited)\n", ""),
 (H, "the result file of PM-2 is not used", "collectors._json_file(str(HARDENING_RESULT))[0] or {}", "json.loads(_read(str(HARDENING_RESULT)) or \"{}\")"),
 (M, "the warning is not silenced", "        warnings.filterwarnings(\"ignore\", message=\"Parsed a serial number which wasn't positive\")\n", ""),
 (M, "every warning is silenced", "        warnings.filterwarnings(\"ignore\", message=\"Parsed a serial number which wasn't positive\")\n", "        warnings.simplefilter(\"ignore\")\n"),
 (M, "silenced for the whole program", "    with warnings.catch_warnings():\n        warnings.filterwarnings", "    if True:\n        warnings.filterwarnings"),
 (M, "the key is read outside of the try", "            subject, issuer = cert.subject.rfc4514_string(), cert.issuer.rfc4514_string()\n        except Exception:  # noqa: BLE001 - try the other shape\n            continue\n",
  "            subject, issuer = cert.subject.rfc4514_string(), cert.issuer.rfc4514_string()\n        except ValueError:\n            continue\n"),
 (M, "the names are read outside of the try", "            subject, issuer = cert.subject.rfc4514_string(), cert.issuer.rfc4514_string()\n        except Exception:  # noqa: BLE001 - try the other shape\n            continue\n",
  "        except Exception:  # noqa: BLE001 - try the other shape\n            continue\n        subject, issuer = cert.subject.rfc4514_string(), cert.issuer.rfc4514_string()\n"),
 (M, "an unreadable certificate counts as one", "    a = Authority(variable=name, raw_data=data, kind=\"unparsed\")\n", "    a = Authority(variable=name, raw_data=data, kind=\"x509\")\n"),
 (M, "the certificates of the db are read again", "                mb.db_present = len(v.data) > 0\n",
  "                mb.db_present = len(v.data) > 0\n                for sl in uefi.parse_signature_lists(v.data):\n                    for ent in sl.entries:\n                        if sl.type == \"x509\":\n                            x509.load_der_x509_certificate(ent.data)\n"),
 (U, "a time limit shorter than the wait", "TimeoutStartSec=120", "TimeoutStartSec=15"),
]
copy = scratch / "tree-mut"
shutil.rmtree(copy, ignore_errors=True)
shutil.copytree(tree, copy, ignore=shutil.ignore_patterns("evidence", ".git", "__pycache__", "release", "host-container"))
env = dict(os.environ, PYTHONPATH="src", PYTHONDONTWRITEBYTECODE="1")
def run(f):
    p = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *T[f]], cwd=copy, env=env, capture_output=True, text=True, timeout=900)
    failed = [l.split("::", 1)[1].split(" - ")[0] for l in p.stdout.splitlines() if l.startswith("FAILED")]
    return p.returncode, failed, p.stdout.strip().splitlines()[-1]
for f in T:
    rc, failed, last = run(f)
    print(f"unchanged, {T[f][0]}: {last}", flush=True)
    assert rc == 0
survived = 0
for f, what, old, new in MUT:
    src = (tree / f).read_text()
    changes = [(old, new)]
    for o, n in changes:
        assert src.count(o) == 1, (what, src.count(o))
        src = src.replace(o, n)
    (copy / f).write_text(src)
    rc, failed, last = run(f)
    shutil.copy(tree / f, copy / f)
    survived += rc == 0
    print(f"{'SURVIVED' if rc == 0 else 'noticed '} | {Path(f).name} | {what} | {', '.join(failed) or last}", flush=True)
print(f"{len(MUT)} changes, {survived} survived")
