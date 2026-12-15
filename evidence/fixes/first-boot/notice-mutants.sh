#!/usr/bin/env bash
# Plant faults in src/tgos/dashboard/notice.py, one at a time, in a copy of the repository, and run tests/test_login_notice.py
# against each (E-135). The first three and the fifth are the faults that the review found unnoticed by the first tests.
# usage: evidence/fixes/first-boot/notice-mutants.sh   (from the repository's root)
set -u
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
cp -a src tests packaging "$work"/
N="$work/src/tgos/dashboard/notice.py"; cp "$N" "$work/orig"
run() {
  printf '%-48s ' "$1"
  (cd "$work" && timeout 120 env PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/test_login_notice.py 2>&1 | tail -1)
  cp "$work/orig" "$N"
}
py() { python3 - "$N" "$1" "$2" <<'PY'
import sys
from pathlib import Path
p = Path(sys.argv[1]); s = p.read_text(); assert s.count(sys.argv[2]) == 1, sys.argv[2]; p.write_text(s.replace(sys.argv[2], sys.argv[3]))
PY
}
run "M0 no fault"
py 'if not sent or not values or values[0] != sent[0]:' 'if not sent or not values:'; run "M1 another notice's click opens the dashboard"
py 'if member == "ActionInvoked" and values[1] in OPEN:' 'if member == "ActionInvoked":'; run "M2 any action opens the dashboard"
py '    if notice is None:
        return 0' '    first_time(mark_path(sources.local_boot_id(), env))
    if notice is None:
        return 0'; run "M3 a met start uses up the mark"
py '        if waited >= wait:' '        if False:'; run "M4 the wait never ends"
py '        mark.unlink(missing_ok=True)' '        pass'; run "M5 a notice never shown keeps the mark"
py 'if "body-markup" in caps else notice.body' 'if True else notice.body'; run "M6 markup also for a service without it"
py 'if not isinstance(verdict, dict) or verdict.get("state") != "not_met":' 'if not isinstance(verdict, dict) or verdict.get("state") == "met":'; run "M7 a virtual TPM gets the notice"
py 'if isinstance(meta, dict) and meta.get("boot_id") == me:' 'if isinstance(meta, dict):'; run "M8 an earlier start's result counts"
py '        if refused:' '        if False:'; run "M9 a file others could write counts"
