#!/usr/bin/env bash
# Many starts in a row with the changed files, by turns with a splash process that ends 1 s late and with a normal one. One line per start.
# Stops and leaves the VM as it is when a start does not come up within 20 minutes. usage: series.sh COUNT OUTFILE
source /work/tgos/lab/lib.sh
set +e
S=/srv/tgos-lab/work/status
mkdir -p "$S/series"
echo "# VIRTUAL (lab VM, vTPM). Starts in a row with the changed files ($(sha256sum "$S/new/helper.py" | cut -c1-12) helper.py). Times in seconds since the start of the kernel." >"$2"
for i in $(seq "$1"); do
  splash=$([[ $((i % 2)) == 1 ]] && echo slow || echo normal)
  rm -f "$S/series/$i.txt"
  timeout 1200 bash "$S/vm/vm-boots.sh" boot new "$splash" "$S/series/$i.txt" >/dev/null 2>&1
  python3 -I - "$i" "$splash" "$S/series/$i.txt" >>"$2" <<'P' || { echo "$i $splash: NOT UP within 20 minutes, $(date -u +%FT%TZ)" >>"$2"; break; }
import re
import sys
n, splash, path = sys.argv[1:]
try:
    s = open(path).read()
    at = lambda what: float(re.search(r"^\[ *([0-9.]+)\] systemd\[1\]: " + what, s, re.M)[1])  # noqa: E731
    ended = int(re.search(r"ExecMainExitTimestampMonotonic=(\d+)", s)[1]) / 1e6
    waited = re.search(r"\]: (waited .*)", s)
    print(f"{n:>2} {re.search('boot of ([^ ]+Z)', s)[1]} {splash:6} unit over {at('Finished plymouth-quit-wait'):8.3f} | check began {at('Starting tgos-status'):8.3f}"
          f" | plymouthd gone {ended:8.3f} | {re.search('^verdict: ([^ ]+)', s, re.M)[1]} | PM-2 {re.search('^PM-2 ([^ :]+)', s, re.M)[1]}"
          f" | {waited[1] if waited else 'no wait'}")
except Exception as e:
    print(f"{n} {splash}: no complete report: {e!r}", file=sys.stderr)
    sys.exit(1)
P
done
echo "# end $(date -u +%FT%TZ)" >>"$2"
