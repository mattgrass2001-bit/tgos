#!/usr/bin/env python3
"""Planted faults in the date floor of lab/image-build.sh and lab/bases.sh (KI-09, D-088, E-176): each one in a copy of the repository, then
tests/test_image_date_floor.py, which must fail. Usage, from the repository's root:
python3 evidence/fixes/take-back-date/mutants.py > evidence/fixes/take-back-date/mutants.txt (about one minute)"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
B, S = "lab/image-build.sh", "lab/bases.sh"
MUTANTS = [
    ("the floor never read", B, 'if [[ -n "${IMAGE_DATE_FLOOR:-}" ]]; then', "if false; then"),
    ("the floor always used, also when the base is later", B, "  if (( FLOOR > SDE )); then", "  if true; then"),
    ("the earlier of the two dates", B, "  if (( FLOOR > SDE )); then", "  if (( FLOOR < SDE )); then"),
    ("the date decided after the context got its times", B, "  find \"$CTX\" -exec touch -h -d \"@$SDE\" {} +\n",
     "  find \"$CTX\" -exec touch -h -d \"@$(date -u -d \"$CREATED\" +%s)\" {} +\n"),
    ("the build given the base's date, not the chosen one", B, '    --source-date-epoch "$SDE" --rewrite-timestamp \\\n',
     '    --source-date-epoch "$(date -u -d "$CREATED" +%s)" --rewrite-timestamp \\\n'),
    ("no check of the form: any text date(1) reads", B, '  [[ "$IMAGE_DATE_FLOOR" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$ ]] && FLOOR=',
     "  true && FLOOR="),
    ("a looser form: no seconds needed", B, "T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$ ]]", "T[0-9]{2}:[0-9]{2}(:[0-9]{2})?Z$ ]]"),
    ("a looser form: any zone", B, "T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$ ]]", "T[0-9]{2}:[0-9]{2}:[0-9]{2}(Z|[+-][0-9:]+)$ ]]"),
    ("a looser form: no anchor at the start", B, '=~ ^[0-9]{4}-', '=~ [0-9]{4}-'),
    ("an impossible day passes the form and is not refused", B, ' && FLOOR=$(date -u -d "$IMAGE_DATE_FLOOR" +%s 2>/dev/null) \\\n',
     ' && FLOOR=$(date -u -d "${IMAGE_DATE_FLOOR:0:10}" +%s 2>/dev/null || echo 0) \\\n'),
    ("a bad floor only warned about", B, "    || die \"IMAGE_DATE_FLOOR in lab/bases.sh is not a date like", "    || log \"IMAGE_DATE_FLOOR in lab/bases.sh is not a date like"),
    ("the floor taken from the environment", S, 'IMAGE_DATE_FLOOR=""\n', 'IMAGE_DATE_FLOOR="${IMAGE_DATE_FLOOR:-}"\n'),
    ("the floor set twice in lab/bases.sh", S, 'IMAGE_DATE_FLOOR=""\n', 'IMAGE_DATE_FLOOR=""\nIMAGE_DATE_FLOOR=""\n'),
    ("a floor later than now accepted", B, '  (( FLOOR <= $(date -u +%s) )) || die', '  true || die'),
    ("a floor decades later than now accepted", B, '  (( FLOOR <= $(date -u +%s) )) || die', '  (( FLOOR <= $(date -u +%s) + 86400 * 365 * 80 )) || die'),
    ("lowercase t and z accepted", B, '[[ "$IMAGE_DATE_FLOOR" =~ ^[0-9]{4}', '[[ "${IMAGE_DATE_FLOOR^^}" =~ ^[0-9]{4}'),
    ("the floor only for the desktop image", B, 'if [[ -n "${IMAGE_DATE_FLOOR:-}" ]]; then', 'if [[ -n "${IMAGE_DATE_FLOOR:-}" && $VARIANT == desktop ]]; then'),
    ("the floor only for the NVIDIA image", B, 'if [[ -n "${IMAGE_DATE_FLOOR:-}" ]]; then', 'if [[ -n "${IMAGE_DATE_FLOOR:-}" && $VARIANT != desktop ]]; then'),
    ("an equal floor named as the date used", B, "  if (( FLOOR > SDE )); then", "  if (( FLOOR >= SDE )); then"),
    ("the floor not named in the log", B, '  log "image date: $FLOOR_NOTE"\n', ""),
    ("the record of the build does not name the floor", B, '  [[ -z "$FLOOR_NOTE" ]] || echo "image date:        $FLOOR_NOTE"\n', ""),
    ("the record of the build changed without a floor", B, '  echo "SOURCE_DATE_EPOCH: $SDE (--rewrite-timestamp)"\n', '  echo "SOURCE_DATE_EPOCH: $SDE (--rewrite-timestamp, the image date)"\n'),
]


def tests(w: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/test_image_date_floor.py"], cwd=w,
                          capture_output=True, text=True, timeout=600, env={"PYTHONPATH": "src", "PATH": "/usr/bin:/bin"})


def take_back_run() -> bool:
    """Not a fault: the take-back's own release run, with a floor in lab/bases.sh, runs these tests too (lab/release-build.sh, tests.yml). They must pass."""
    with tempfile.TemporaryDirectory(prefix="tgos-floor-set-") as tmp:
        w = Path(tmp) / "w"
        shutil.copytree(REPO, w, ignore=shutil.ignore_patterns(".git", "__pycache__", "evidence"))
        p = w / S
        p.write_text(p.read_text().replace('IMAGE_DATE_FLOOR=""\n', 'IMAGE_DATE_FLOOR="2026-12-07T04:44:02Z"   # 0.1.8, the later of its two dates\n'))
        r = tests(w)
        print(f"{'passes' if r.returncode == 0 else 'FAILS '}  with a floor set in lab/bases.sh, as in a take-back's release run: {(r.stdout.strip().splitlines() or ['?'])[-1]}")
        return r.returncode == 0


def main() -> int:
    ok_with_floor = take_back_run()
    caught = 0
    for name, f, a, b in MUTANTS:
        with tempfile.TemporaryDirectory(prefix="tgos-mutant-") as tmp:
            w = Path(tmp) / "w"
            shutil.copytree(REPO, w, ignore=shutil.ignore_patterns(".git", "__pycache__", "evidence"))
            p = w / f
            s = p.read_text()
            if s.count(a) != 1:
                print(f"NOT APPLIED  {name} ({s.count(a)} matches)")
                continue
            p.write_text(s.replace(a, b))
            r = tests(w)
            last = (r.stdout.strip().splitlines() or ["?"])[-1]
            ok = r.returncode != 0
            caught += ok
            print(f"{'caught' if ok else 'MISSED'}  {name}: {last}")
    print(f"{caught} of {len(MUTANTS)} caught")
    return 0 if caught == len(MUTANTS) and ok_with_floor else 1


if __name__ == "__main__":
    sys.exit(main())
