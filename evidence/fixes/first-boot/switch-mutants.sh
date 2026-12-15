#!/usr/bin/env bash
# Plant faults in tools/switch-from-bazzite.py, one at a time, in a copy of the repository, and run
# tests/test_switch_from_bazzite.py against each (E-136). M1 to M6 are the faults that the independent review found unnoticed
# by the first 28 tests; M7 to M14 are faults in what its findings changed.
# usage: evidence/fixes/first-boot/switch-mutants.sh   (from the repository's root)
set -u
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
cp -a src tests tools image lab data .github "$work"/
N="$work/tools/switch-from-bazzite.py"; cp "$N" "$work/orig"
run() {
  printf '%-56s ' "$1"
  (cd "$work" && timeout 120 env PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/test_switch_from_bazzite.py 2>&1 | tail -1)
  cp "$work/orig" "$N"
}
py() { python3 - "$N" "$1" "$2" <<'PY'
import sys
from pathlib import Path
p = Path(sys.argv[1]); s = p.read_text(); assert s.count(sys.argv[2]) == 1, sys.argv[2]; p.write_text(s.replace(sys.argv[2], sys.argv[3]))
PY
}
SWITCH='        sw = runner(["bootc", "switch", "--enforce-container-sigpolicy", target], check=False, live=True, env=env)'
run "M0 no fault"
py '    try:
        for f in install_rule(root):' '    runner(["bootc", "switch", "--enforce-container-sigpolicy", target], check=False, live=True, env=dict(os.environ, CONTAINERS_POLICY_JSON=POLICY))
    try:
        for f in install_rule(root):'; run "M1 the switch runs before the rule is written"
py 'The switch did not start.")
        return 2' 'The switch did not start.")'; run "M2 the switch runs although the rule failed"
py '    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(text)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise' '    path.write_text(text)
    os.chmod(path, mode)'; run "M3 files written in place, not atomically"
py '    return next((d for d in rpm.get("deployments") or [] if d.get("booted")), {})' '    return (rpm.get("deployments") or [{}])[0]'; run "M4 the first deployment taken as the running one"
py '                 "requested-local-packages": "local packages installed with rpm-ostree install",
' ''; run "M5 local packages not named"
py 'enrolled = True if "already enrolled" in (key.stdout + key.stderr) else (False if key.returncode == 0 else None)' 'enrolled = key.returncode == 0'; run "M6 an enrolled key read as not enrolled"
py '    env = dict(os.environ, CONTAINERS_POLICY_JSON=POLICY)' '    env = None'; run "M7 bootc may read a policy.json in root's home"
py 'check=False, live=True, env=env)' 'check=False, env=env)'; run "M8 the switch's download hidden, with a time limit"
py '    except (KeyboardInterrupt, OSError, subprocess.SubprocessError) as exc:' '    except subprocess.CalledProcessError as exc:'; run "M9 a stopped switch ends in a traceback"
py '           or dep.get("container-image-reference"))' ')'; run "M10 no image name when bootc names none"
py '        if not (dep.get("booted") or dep.get("staged")):' '        if not dep.get("booted"):'; run "M11 a change loaded for the next start not named"
py '    if problem:
        problems.append(problem' '    if False:
        problems.append(problem'; run "M12 the policy is not checked before the question"
py '    elif have is None or want is None:' '    elif False:'; run "M13 unreadable versions do not stop it"
py '    if policy.get("default") == [{"type": "insecureAcceptAnything"}]:' '    if False:'; run "M14 a policy that accepts anything is not named"
