#!/usr/bin/bash
# After each restart into 0.1.10: what this start shows, for D-140 (K-10's pass and `met` on a counted protected start) and
# D-226 (the fs-verity walk's length and syncs). Usage: after-restart-0110.sh LABEL (start1, start2, ...). Run as the normal user, after the
# login; it uses sudo. Output: a new folder next to this script (outside the repository). Files outside private/ are redacted (UUIDs, the home
# folder) and checked with CONTRIBUTING.md rule 4's pattern at the end; private/ holds what must not be published.
#   1  wait until the walk (tgos-verity-migrate) has ended in this start, at most 45 minutes; nothing is started or stopped
#   2  tools/first-start-report.py of the tag v0.1.10 (read-only, redacted; without --ek-template)
#   3  version, mode, failed units, greenboot, GRUB's counting variables, whether GRUB counted this start (PCR 8's commands), whether the next
#      start is armed (D-176), the counting program's lines of this start and the one before
#   4  tgos status --json; tgos bootentries status; the closed modules; tgos-gpu-runtime-pm
#   5  tgos attest against the development verifier of v0.1.10 on 127.0.0.1 (as E-282: the verifier as this user, --require-physical, the agent
#      with --allow-insecure-http and the pinned key of the verifier this script started); verify-result --require-met --require-pass K-10; the
#      TPM's persistent handles, NV indices, lockout counter and state read before and after with tpm2_getcap (read-only; the agent makes
#      transient keys only); the verifier's state (it holds the EK certificate) is deleted afterwards
set -uo pipefail
LABEL=${1:?a label, for example start1}
WANT=sha256:221fb451b233c1b4900556e849d68af84f3297f3976f57afcf1e1df5e10b4319
CK=${CK:?a clean checkout of the tag v0.1.10, for example a git worktree}   # its verifier, report tool and parser are used
PORT=8089
HERE=$(cd "$(dirname "$0")" && pwd); OUT=$HERE/$LABEL-$(date -u +%Y%m%dT%H%M%SZ); P=$OUT/private; mkdir -m 700 "$OUT" "$P"
exec > >(tee -a "$P/run.log") 2>&1
log() { echo "[$(date -u +%T)] $*"; }
mask() { sed -E "s|$HOME|~|g; s|/var/home/[^/ ]+|~|g; s/[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}/<UUID>/g; s/\b[0-9A-F]{4}-[0-9A-F]{4}\b/<VOLID>/g"; }
[[ "$(git -C "$CK" rev-parse HEAD)" == "$(git -C "$CK" rev-parse 'v0.1.10^{commit}')" && -z "$(git -C "$CK" status --porcelain)" ]] \
  || { log "STOP: the checkout is not a clean v0.1.10"; exit 1; }
up() { cut -d' ' -f1 /proc/uptime | cut -d. -f1; }
U=tgos-verity-migrate.service

log "1. the walk"
while (( $(up) < 240 )); do sleep 5; done                 # the timer starts the walk two minutes into the start
t=$SECONDS
while (( SECONDS - t < 2700 )); do
  s=$(systemctl show -P ActiveState $U); e=$(systemctl show -P ExecMainExitTimestampMonotonic $U); j=$(systemctl list-jobs --no-legend $U)
  [[ -z $j && ! $s =~ ^(active|activating|reloading|deactivating)$ ]] && { [[ $e != 0 ]] || (( $(up) > 900 )); } && break
  sleep 15
done
waited=$((SECONDS - t))
systemctl show $U -P ActiveState -P Result -P ExecMainStartTimestampMonotonic -P ExecMainExitTimestampMonotonic -P ExecMainStatus > "$OUT/walk-unit.txt"
journalctl -b -u $U -o short-monotonic --no-pager | mask > "$OUT/walk-journal.txt"
journalctl -b -1 -u $U -o short-monotonic --no-pager 2>/dev/null | mask > "$OUT/walk-journal-previous-start.txt"
python3 -I - "$OUT/walk-unit.txt" "$OUT/walk-journal.txt" "$OUT/walk-journal-previous-start.txt" "$waited" <<'PY' | tee "$OUT/walk.txt"
import re, sys
st, res, a, b, code = (open(sys.argv[1]).read().split("\n") + [""] * 5)[:5]
j, prev, waited = open(sys.argv[2]).read(), open(sys.argv[3]).read(), int(sys.argv[4])
T = lambda line: float(re.match(r"\[\s*([\d.]+)\]", line).group(1))
lines = j.splitlines()
first = [i for i, l in enumerate(lines) if "Starting tgos-verity-migrate.service" in l]
runs_in_start = len(first)
if first:                                                          # the longest run of this start is judged
    parts = [lines[a:b] for a, b in zip(first, first[1:] + [len(lines)])]
    span = lambda p: (lambda x: max(x) - min(x))([T(l) for l in p if re.match(r"\[\s*[\d.]+\]", l)] or [0])
    lines = max(parts, key=span); j = "\n".join(lines)
stopped = "the next start does the rest" in j
starts = [T(l) for l in lines if "Starting tgos-verity-migrate.service" in l or ("Started tgos-verity-migrate.service" in l and not any("Starting tgos-verity-migrate" in x for x in lines))]
ends = [T(l) for l in lines if re.search(r"tgos-verity-migrate: done;|tgos-verity-migrate\.service: (Deactivated successfully|Failed|Main process exited)", l)]
syncs = [(int(n), float(s)) for n, s in re.findall(r"synced its filesystem (\d+) times in ([\d.]+) s", j)]
print(f"unit: {st} ({res}), exit {code}; runs in this start: {max(runs_in_start, len(starts))}, the longest one is judged; the script waited {waited} s")
if st in ("active", "activating") or (a not in ("", "0") and b in ("", "0")):
    print(f"D-226: NOT MEASURED, the walk still runs (since {int(a)/1e6:.0f} s of this start)" if a not in ("", "0") else "D-226: NOT MEASURED, still running")
elif starts and ends:
    length = max(ends) - min(starts); n = sum(x for x, _ in syncs); s = sum(y for _, y in syncs)
    mean = s / n if n else 0.0
    print(f"the walk ran from {min(starts):.1f} s to {max(ends):.1f} s of this start: {length:.1f} s; syncs: {n} in {s:.1f} s, mean {mean:.3f} s")
    print(f"marked: {len(re.findall(r'has fs-verity: marked', j))} deployment(s); 'done' line: {'done;' in j}; nothing to do: {'nothing to do' in j or (not syncs and length < 30)}")
    last = prev[prev.rfind("Starting tgos-verity-migrate"):] if "Starting tgos-verity-migrate" in prev else ""
    cut = last and ("Stopping tgos-verity-migrate.service" in last or "the next start does the rest" in last or not re.search(r"done;|Deactivated successfully", last))
    if stopped: print("D-226: NOT MEASURED WHOLE: the walk was asked to stop; the next start does the rest")
    elif res != "success": print("D-226: NOT MEASURED, the walk failed")
    elif not syncs and length < 30: print("D-226: nothing to measure, this walk had nothing to do")
    elif cut: print("D-226: NOT MEASURED WHOLE: the previous start's walk was cut by a restart (see walk-journal-previous-start.txt)")
    elif length > 300 or mean > 1: print(f"D-226: the VM's slowness: {'more than 300 s' if length > 300 else ''} {'more than 1 s per sync' if mean > 1 else ''} -> stable does not move")
    else: print("D-226: within its limits (300 s, 1 s per sync)")
else:
    print("the walk did not run in this start (no start line); D-226 is measured in the start where it ran")
PY

log "2. first-start report"
sudo python3 -I -B "$CK/tools/first-start-report.py" "$OUT/report" > "$P/first-start-report.out" 2>&1; echo "first-start-report exit $?"
grep -E "^(PASS|FAIL|NOT SEEN|INFO)|RESULT|verdict" "$OUT/report/report.md" 2>/dev/null | head -5 | mask

log "3. version, mode, units, greenboot, counting"
rpm-ostree status --json > "$P/rpm-ostree-status.json"
python3 -I - "$P/rpm-ostree-status.json" "$WANT" <<'PY' | tee "$OUT/version.txt"
import json, sys
d = json.load(open(sys.argv[1])); want = sys.argv[2]
dig = lambda x: x.get("container-image-reference-digest") or (x.get("base-commit-meta") or {}).get("ostree.manifest-digest")
for i, x in enumerate(d["deployments"]):
    print(f"{i}: {'booted' if x.get('booted') else 'staged' if x.get('staged') else 'other '} {x.get('version')} {dig(x)} {x.get('container-image-reference')}")
b = [x for x in d["deployments"] if x.get("booted")][0]
print("booted is the published 0.1.10:", dig(b) == want, "| something staged:", any(x.get("staged") for x in d["deployments"]))
PY
m=$(grep -oE 'tgos\.mode=[a-z]+' /proc/cmdline || echo "tgos.mode=(none)"); echo "mode: $m" | tee "$OUT/mode.txt"
systemctl --failed --no-legend --plain | awk '{print $1}' > "$P/failed-units.txt"
echo "failed units: $(wc -l < "$P/failed-units.txt") (names in private/)" | tee "$OUT/failed.txt"
{ systemctl show greenboot-healthcheck.service -P ActiveState -P Result; journalctl -b -u greenboot-healthcheck.service -o short-monotonic --no-pager | tail -40; } | mask > "$OUT/greenboot.txt"
grep -E "Result|passed|failed|GREEN|RED" "$OUT/greenboot.txt" | tail -3
sudo grep -E '^(boot_counter|boot_success|boot_indeterminate|tgos_counted|tgos_left|greenboot_next_deployment_id|fallback)=' /boot/grub2/grubenv > "$P/grubenv.txt"
sed -E 's/=([0-9a-f]{19})[0-9a-f]+/=\1…/; s/(running:)([0-9a-f:]{19})[0-9a-fsha:]+/\1\2…/' "$P/grubenv.txt" | tee "$OUT/grubenv.txt"
{ echo "## this start, tgos-failed-updates"; journalctl -b -t tgos-failed-updates -o short-monotonic --no-pager
  echo "## the start before, tgos-failed-updates"; journalctl -b -1 -t tgos-failed-updates -o short-monotonic --no-pager
  echo "## this start, the counting units"; journalctl -b -u tgos-count-after-check.service -u tgos-count-next-starts.service -o short-monotonic --no-pager
  echo "## tgos-count-after-check"; systemctl show tgos-count-after-check.service -P ActiveState -P Result; } 2>&1 | mask > "$OUT/counting-journal.txt"
sudo cat /sys/kernel/security/tpm0/binary_bios_measurements > "$P/bios-measurements.bin"; sudo chown "$(id -u):$(id -g)" "$P/bios-measurements.bin"
python3 -I -B -c 'import sys; sys.path.insert(0, sys.argv[1]); from tgos.eventlog import tcg
log = tcg.parse(open(sys.argv[2], "rb").read())
[print(f"#{e.index} {e.type_name}: {e.text()}") for e in log.by_pcr(8)]' "$CK/src" "$P/bios-measurements.bin" | mask > "$OUT/pcr8-commands.txt"
python3 -I - "$OUT/pcr8-commands.txt" "$P/grubenv.txt" "$P/rpm-ostree-status.json" <<'PY' | tee "$OUT/counted.txt"
import json, re, sys
t = open(sys.argv[1]).read()
env = dict(l.strip().split("=", 1) for l in open(sys.argv[2]) if "=" in l)
d = json.load(open(sys.argv[3])); b = [x for x in d["deployments"] if x.get("booted")][0]
names = {b.get("container-image-reference-digest") or "", b.get("checksum") or ""} - {""}
test = re.findall(r"grub_cmd: \[ -n (\S*) +-a (\S*) = 0 \]", t)
dec, ended = "decrement boot_counter" in t, "grub_cmd: set default=1" in t
print(f"GRUB's greenboot test: {test}; 'decrement boot_counter' measured: {dec}; count ended ('set default=1'): {ended}")
print("THIS START WAS COUNTED BY GRUB:", bool(dec and any(n and s == "0" for n, s in test)) and not ended)
x = env.get("greenboot_next_deployment_id", "")
armed = (env.get("boot_counter", "").lstrip("-").isdigit() and env.get("boot_success") == "0" and env.get("tgos_counted", "") == "running:" + x
         and x in names and not any(y.get("staged") for y in d["deployments"]))
print("THE NEXT START IS ARMED (D-176: boot_counter, boot_success=0, tgos_counted=running:X, greenboot_next_deployment_id=X = this deployment, "
      f"nothing staged): {armed}  (boot_counter={env.get('boot_counter')!r}, boot_success={env.get('boot_success')!r}, X names the booted deployment: {x in names})")
PY

log "4. status, boot entries, modules"
sudo tgos status --json > "$P/status.json"; echo "tgos status exit $?" | tee "$OUT/status-exit.txt"
python3 -I -c 'import json,sys; d=json.load(open(sys.argv[1])); v=(d.get("verdicts") or {}).get("eac_linux_v2_platform_requirements") or d.get("verdict"); print("verdict:", json.dumps(v)[:400]); print([(c["id"], c["status"]) for c in d.get("checks", [])])' "$P/status.json" 2>&1 | mask | tee -a "$OUT/status-exit.txt"
sudo tgos bootentries status 2>&1 | mask > "$OUT/bootentries.txt"; echo "bootentries exit ${PIPESTATUS[0]}" | tee -a "$OUT/bootentries.txt"
{ { sed -n 's/^blacklist \([A-Za-z0-9_-]*\).*/\1/p' "$CK"/image/files/usr/lib/modprobe.d/tgos-closed-*.conf; echo algif_aead; } | tr - _ | sort -u > "$P/closed.txt"
  echo "closed modules of this version: $(wc -l < "$P/closed.txt"); loaded now:"
  lsmod | awk 'NR > 1 {print $1}' | grep -xFf "$P/closed.txt"; echo "grep exit $? (1: none of them loaded)"; } | tee "$OUT/modules.txt"
journalctl -b -k -t tgos-gpu-runtime-pm -o short-monotonic --no-pager | mask > "$OUT/gpu-runtime-pm.txt"

log "5. attestation against the development verifier of v0.1.10 on 127.0.0.1:$PORT"
tpmstate() {  # FILE: the parts that must not change, each with its tool's exit code
  local f=$1 h rc=0
  : > "$f"
  for h in handles-persistent handles-nv-index; do echo "## $h" >> "$f"; sudo tpm2_getcap -T device:/dev/tpmrm0 $h >> "$f" 2>&1 || rc=1; done
  echo "## properties-variable" >> "$f"; sudo tpm2_getcap -T device:/dev/tpmrm0 properties-variable > "$f.var" 2>&1 || rc=1
  grep -A8 -E "TPM2_PT_PERMANENT|TPM2_PT_STARTUP_CLEAR" "$f.var" >> "$f"
  return $rc
}
lockout() { grep -oE "TPM2_PT_LOCKOUT_COUNTER: *0x[0-9a-fA-F]+" "$1.var" | head -1 | awk '{print $2}'; }       # tpm2-tools 5.x: one line, hex
inlock() { grep -A8 "TPM2_PT_PERMANENT" "$1.var" | grep -E "inLockout:" | awk '{print $2}' | head -1; }
tpmstate "$P/tpm-before.txt"; tb=$?
ss -ltn "sport = :$PORT" | grep -q LISTEN && { log "STOP before the attestation: port $PORT is in use"; exit 1; }
VS=$(mktemp -d "$P/verifier-state.XXXX")
( cd "$CK" && exec env PYTHONPATH="$CK/src" PYTHONDONTWRITEBYTECODE=1 python3 -m tgos verifier --host 127.0.0.1 --port $PORT --state "$VS" --require-physical \
    --trust-physical-dir data/tpm-roots/physical --physical-intermediates-dir data/tpm-roots/intermediates ) > "$P/verifier.log" 2>&1 &
vp=$!; trap 'kill $vp 2>/dev/null; rm -rf "$VS"' EXIT
key=""; for _ in $(seq 60); do key=$(curl -fs "http://127.0.0.1:$PORT/v1/verifier" | python3 -I -c 'import json,sys; d=json.load(sys.stdin); print(d["public_key"]); print("verifier:", d.get("version"), "require_physical_tpm:", d.get("require_physical_tpm"), "qualified_signer_check:", d.get("qualified_signer_check"), file=sys.stderr)' 2>"$OUT/verifier-info.txt") && [[ -n $key ]] && break; sleep 1; done
mine=$(ss -ltnpH "sport = :$PORT" | grep -c "pid=$vp,")
if [[ -z $key ]] || ! kill -0 $vp 2>/dev/null || (( mine != 1 )); then
  log "NO ATTESTATION: the listener on $PORT is not the verifier this script started (key: ${key:+yes}, pid alive, listener pid matches: $mine)"; tail -5 "$P/verifier.log" | mask
else
  cat "$OUT/verifier-info.txt"
  sudo tgos attest --verifier "http://127.0.0.1:$PORT" --allow-insecure-http --verifier-key "$key" --json > "$P/attest.json" 2> "$P/attest.err"; arc=$?
  echo "tgos attest exit $arc" | tee "$OUT/attest-exit.txt"; head -3 "$P/attest.err" | mask
  (cd "$CK" && env PYTHONPATH="$CK/src" PYTHONDONTWRITEBYTECODE=1 python3 -m tgos verify-result --public-key "$key" --require-met --require-pass K-10 "$P/attest.json") 2>&1 | mask > "$OUT/verify-result.txt"
  echo "verify-result --require-met --require-pass K-10 exit ${PIPESTATUS[0]}" | tee -a "$OUT/verify-result.txt"
  python3 -I - "$P/attest.json" <<'PY' | tee "$OUT/attest-summary.txt"
import json, re, sys
try: d = json.load(open(sys.argv[1]))
except Exception as e: print("no result:", e); sys.exit()
r = d.get("result", {}); v = r.get("verdicts", {}).get("eac_linux_v2_platform_requirements", {})
print("verdict:", v.get("state"), "| failing:", v.get("failing"), "| not evaluated:", v.get("not_evaluated"), "| unverified:", v.get("unverified"))
print("hardware trust:", (r.get("platform") or {}).get("tpm_trust"), "| authenticated:", d.get("authenticated"), "| boot mode:", (r.get("boot") or {}).get("mode"))
cut = lambda s: re.sub(r"\b[0-9a-f]{32,}\b", lambda m: m.group(0)[:16] + "...", re.sub(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}", "<UUID>", s))
for c in r.get("checks", []):
    print(f"  {c['id']:6} {c['status']:8} {cut(c.get('detail',''))[:300]}")
PY
fi
kill $vp 2>/dev/null; wait $vp 2>/dev/null; rm -rf "$VS"; trap - EXIT
tpmstate "$P/tpm-after.txt"; ta=$?
{ if (( tb || ta )); then echo "TPM state NOT READ (tpm2_getcap failed before: $tb, after: $ta)"
  elif diff -q "$P/tpm-before.txt" "$P/tpm-after.txt" >/dev/null; then echo "TPM persistent handles, NV indices and permanent/startup flags: the same before and after"
  else echo "TPM persistent handles, NV indices or flags: CHANGED (see private/)"; fi
  lb=$(lockout "$P/tpm-before.txt"); la=$(lockout "$P/tpm-after.txt"); echo "lockout counter before: ${lb:-?}, after: ${la:-?}; inLockout after: $(inlock "$P/tpm-after.txt")"; } | tee "$OUT/tpm-state.txt"
leak=$(grep -rlE "/home/|/var/home|@[a-z0-9.-]+\.(com|org|net)|([0-9a-f]{2}:){5}[0-9a-f]{2}|ata-|wwn-|BEGIN CERTIFICATE" "$OUT" --exclude-dir=private | grep -v "/private/" || true)
[[ -z $leak ]] && log "rule 4 check: nothing found outside private/" || log "rule 4 check: NOT READY, look at: $(echo $leak | sed "s|$OUT/||g")"
log "done: $(basename "$OUT")"
