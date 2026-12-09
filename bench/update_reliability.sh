#!/usr/bin/env bash
# TGOS update-reliability harness for bootc targets (TGOS images): upgrade/switch -> rollback -> roll-forward cycles,
# verifying after every reboot that the booted deployment is the expected one AND that Protected Gaming Mode
# survived the update (protected kernel parameters from /usr/lib/bootc/kargs.d on the measured command line,
# tgos.mode=protected, General-mode GRUB entries regenerated for the new deployment) and that a one-shot General
# boot returns to Protected Gaming Mode afterwards.
#
# usage: update_reliability.sh TARGET [--dry-run] [--json] [--cycles N] [--image REF] [--timeout SECS] [--no-general]
#   TARGET: --local | --vm NAME (lab VM, run as root in tgos-lab) | --ssh USER@HOST[:PORT] [--key FILE]
#   --dry-run   read-only: collect and check the current state, print the plan; changes nothing (works with --local)
#   --image REF the first cycle does `bootc switch REF` instead of `bootc upgrade` (e.g. a newer localhost/tgos tag
#               pushed to a registry the target can reach, or a containers-storage ref)
# Real cycles reboot the target several times, so they must be driven from another machine (--vm / --ssh).
# Exit: 0 pass (or dry-run with no problem found) / 1 a check failed / 3 not a bootc system / 2 usage error.
# Output: human log on stderr; with --json one JSON summary document on stdout.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MODE=""; VMNAME=""; SSHSPEC=""; KEY=""; DRY=0; JSON=0; CYCLES=1; IMAGE=""; TIMEOUT=420; GENERAL=1
while [[ $# -gt 0 ]]; do
  case "$1" in
    --local) MODE=local; shift ;;
    --vm) MODE=vm; VMNAME="$2"; shift 2 ;;
    --ssh) MODE=ssh; SSHSPEC="$2"; shift 2 ;;
    --key) KEY="$2"; shift 2 ;;
    --dry-run) DRY=1; shift ;;
    --json) JSON=1; shift ;;
    --cycles) CYCLES="$2"; shift 2 ;;
    --image) IMAGE="$2"; shift 2 ;;
    --timeout) TIMEOUT="$2"; shift 2 ;;
    --no-general) GENERAL=0; shift ;;
    -h|--help) sed -n '2,20p' "$0"; exit 0 ;;
    *) echo "unknown option $1" >&2; exit 2 ;;
  esac
done
[[ -n "$MODE" ]] || { echo "need --local, --vm NAME or --ssh USER@HOST" >&2; exit 2; }
[[ "$MODE" == local && "$DRY" == 0 ]] && { echo "--local supports only --dry-run (real cycles reboot the machine)" >&2; exit 2; }

say() { echo "[update $(date +%H:%M:%S)] $*" >&2; }
EVENTS=()   # JSON fragments

rsh() {   # rsh "command" [stdin]
  case "$MODE" in
    local) bash -c "$1" ;;
    vm) "$HERE/../lab/vm-ssh.sh" "$VMNAME" "$1" ;;
    ssh)
      local host="$SSHSPEC" port=22
      [[ "$SSHSPEC" == *:* ]] && { host="${SSHSPEC%:*}"; port="${SSHSPEC##*:}"; }
      ssh -o BatchMode=yes -o ConnectTimeout=5 ${KEY:+-i "$KEY"} -p "$port" "$host" "$1" ;;
  esac
}
SUDO="sudo -n"; [[ "$MODE" == local && "$(id -u)" == 0 ]] && SUDO=""

# State collector, executed on the target as root. Prints one JSON document.
read -r -d '' COLLECT <<'PYEOF'
import glob, json, os, re, subprocess
def run(c):
    try:
        p = subprocess.run(c, shell=True, capture_output=True, text=True, timeout=120)
        return p.returncode, p.stdout, p.stderr
    except Exception as e:
        return 127, "", str(e)
s = {"ostree_booted": os.path.exists("/run/ostree-booted")}
s["cmdline"] = open("/proc/cmdline").read().strip()
s["boot_id"] = open("/proc/sys/kernel/random/boot_id").read().strip()
rc, out, err = run("bootc status --json")
s["bootc_rc"] = rc
try:
    st = json.loads(out).get("status", {})
except Exception:
    st = {}
def dep(d):
    if not d:
        return None
    img = (d.get("image") or {})
    return {"image": ((img.get("image") or {}).get("image")), "digest": img.get("imageDigest"),
            "version": img.get("version"), "timestamp": img.get("timestamp"),
            "ostree_checksum": ((d.get("ostree") or {}).get("checksum"))}
for k in ("booted", "staged", "rollback"):
    s[k] = dep(st.get(k))
# expected protected kargs = what the image ships for bootc (authoritative), else the repo's canonical list
kargs = []
for f in sorted(glob.glob("/usr/lib/bootc/kargs.d/*.toml")):
    m = re.search(r"kargs\s*=\s*\[(.*?)\]", open(f).read(), re.S)
    if m:
        kargs += re.findall(r'"([^"]+)"', m.group(1))
s["kargs_d"] = kargs
toks = s["cmdline"].split()
s["missing_kargs"] = [k for k in kargs if k not in toks]
m = re.search(r"(?:^|\s)tgos\.mode=(\S+)", s["cmdline"])
s["mode_marker"] = m.group(1) if m else None
rc, out, err = run("tgos mode status --json")
try:
    s["tgos_mode"] = json.loads(out)
except Exception:
    s["tgos_mode"] = {"rc": rc, "error": (err or out)[-300:]}
cfg = ""
for p in ("/boot/grub2/custom.cfg", "/boot/efi/EFI/fedora/custom.cfg"):
    if os.path.exists(p):
        cfg = open(p, errors="replace").read()
        break
# General-mode entries (tgos bootentries): parse the TGOS block (whole file if no markers) into id -> linux args.
b0 = cfg.find("### BEGIN TGOS GENERAL MODE ENTRIES")
b1 = cfg.find("### END TGOS GENERAL MODE ENTRIES", b0 + 1) if b0 >= 0 else -1
blk = cfg[b0:b1] if b0 >= 0 and b1 > b0 else cfg
gen = {}
for m in re.finditer(r"menuentry\s+'((?:[^']|'\\'')*)'\s+--id\s+'?([\w.-]+)'?[^{]*\{(.*?)\}", blk, re.S):
    lm = re.search(r"(?:^|\n)\s*linux\s+([^\n]*)", m.group(3))
    if m.group(2).startswith("tgos-general-"):
        gen[m.group(2)] = lm.group(1).split() if lm else []
s["general_entries"] = sorted(gen)
# The entry that `tgos mode general` selects (tgos-general-0) must boot the deployment that is booted by default
# now: same ostree= argument. (Its kernel path carries ostree's boot checksum, not the commit checksum.)
ost = next((t for t in toks if t.startswith("ostree=")), None)
s["booted_ostree_arg"] = ost
s["general0_matches_booted"] = bool(ost and ost in gen.get("tgos-general-0", []))
rc, out, err = run("grub2-editenv list")
s["grubenv_next_entry"] = (re.search(r"^next_entry=(.*)$", out, re.M) or [None, None])[1]
print(json.dumps(s))
PYEOF

collect() { printf '%s\n' "$COLLECT" | rsh "$SUDO python3 -"; }

jget() { python3 -c 'import json,sys; d=json.load(sys.stdin);
for k in sys.argv[1].split("."):
    d = d.get(k) if isinstance(d, dict) else None
print("" if d is None else (json.dumps(d) if isinstance(d,(dict,list)) else d))' "$1"; }

event() { EVENTS+=("$1"); }

wait_reboot() {   # $1 old boot id
  local old="$1" t0=$SECONDS id
  rsh "$SUDO systemctl reboot" >/dev/null 2>&1 || true
  sleep 5
  while (( SECONDS - t0 < TIMEOUT )); do
    id="$(rsh 'cat /proc/sys/kernel/random/boot_id' 2>/dev/null || true)"
    if [[ -n "$id" && "$id" != "$old" ]]; then echo $((SECONDS - t0)); return 0; fi
    sleep 3
  done
  return 1
}

FAIL=0
check() {   # check NAME JSONSTATE expected-digest(or "") expected-mode
  local name="$1" st="$2" want_digest="$3" want_mode="$4" ok=1 why=()
  local dig missing marker gen
  dig="$(jget booted.digest <<<"$st")"; missing="$(jget missing_kargs <<<"$st")"; marker="$(jget mode_marker <<<"$st")"
  gen="$(jget general_entries <<<"$st")"
  local g0 utd
  g0="$(jget general0_matches_booted <<<"$st")"; utd="$(jget tgos_mode.general_entries_up_to_date <<<"$st")"
  if [[ -n "$want_digest" && "$dig" != "$want_digest" ]]; then ok=0; why+=("booted digest $dig != expected $want_digest"); fi
  if [[ "$want_mode" == protected ]]; then
    [[ "$missing" == "[]" ]] || { ok=0; why+=("protected kargs missing from /proc/cmdline: $missing"); }
    [[ "$marker" == protected ]] || { ok=0; why+=("tgos.mode=$marker (want protected)"); }
    [[ "$gen" != "[]" && -n "$gen" ]] || { ok=0; why+=("no General-mode GRUB entry in custom.cfg"); }
    [[ "$g0" == True ]] || { ok=0; why+=("tgos-general-0 does not boot the booted deployment (ostree= argument differs: General entries stale)"); }
    [[ "$utd" != False ]] || { ok=0; why+=("tgos mode status: general_entries_up_to_date=false"); }
  else
    [[ "$marker" == general ]] || { ok=0; why+=("tgos.mode=$marker (want general)"); }
    [[ "$missing" != "[]" ]] || { ok=0; why+=("protected kargs still present in a General boot"); }
    [[ "$g0" == True ]] || { ok=0; why+=("General boot did not come from tgos-general-0 of the expected deployment"); }
  fi
  local whyj; whyj="$(printf '%s\n' "${why[@]:-}" | python3 -c 'import json,sys; print(json.dumps([l for l in sys.stdin.read().splitlines() if l]))')"
  event "{\"check\": \"$name\", \"ok\": $([[ $ok == 1 ]] && echo true || echo false), \"booted_digest\": \"$dig\", \"mode\": \"$marker\", \"problems\": $whyj, \"state\": $st}"
  if [[ $ok == 1 ]]; then say "PASS $name (digest ${dig:0:19}, mode $marker)"; else say "FAIL $name: ${why[*]}"; FAIL=1; fi
}

finish() {   # finish STATUS REASON
  if [[ "$JSON" == 1 ]]; then
    local ev; ev="$(IFS=,; echo "${EVENTS[*]:-}")"
    printf '{"schema": "tgos-update-reliability/1", "status": "%s", "reason": "%s", "dry_run": %s, "target": "%s", "events": [%s]}\n' \
      "$1" "$2" "$([[ $DRY == 1 ]] && echo true || echo false)" "${VMNAME:-${SSHSPEC:-local}}" "$ev"
  fi
  say "result: $1 - $2"
}

# ---------------------------------------------------------------------------------------------------------- main
S0="$(collect)" || { finish error "could not collect state from the target"; exit 1; }
if [[ "$(jget ostree_booted <<<"$S0")" != "True" || "$(jget bootc_rc <<<"$S0")" != "0" ]]; then
  event "{\"check\": \"preflight\", \"ok\": false, \"state\": $S0}"
  finish not_applicable "target is not a booted bootc/ostree system (ostree_booted=$(jget ostree_booted <<<"$S0"), bootc rc=$(jget bootc_rc <<<"$S0")); nothing to cycle"
  exit 3
fi
D0="$(jget booted.digest <<<"$S0")"
say "booted: $(jget booted.image <<<"$S0") @ ${D0:0:19}  staged: $(jget staged.digest <<<"$S0")  rollback: $(jget rollback.digest <<<"$S0")"
check "preflight" "$S0" "" "$(jget mode_marker <<<"$S0")"
if [[ "$DRY" == 1 ]]; then
  say "plan per cycle: bootc $( [[ -n "$IMAGE" ]] && echo "switch $IMAGE (cycle 1)" || echo upgrade ) -> reboot -> verify ->" \
      "bootc rollback -> reboot -> verify (digest $D0) -> bootc rollback -> reboot -> verify" \
      "$( [[ $GENERAL == 1 ]] && echo '-> tgos mode general -> reboot -> verify general -> reboot -> verify protected')"
  if [[ $FAIL == 0 ]]; then finish dry_run "state checks passed; no changes made"; exit 0; fi
  finish dry_run_problems "current state already fails checks (see events)"; exit 1
fi

for ((c = 1; c <= CYCLES; c++)); do
  say "=== cycle $c/$CYCLES"
  if [[ -n "$IMAGE" && $c == 1 ]]; then
    out="$(rsh "$SUDO bootc switch $IMAGE" 2>&1)"; rc=$?
  else
    out="$(rsh "$SUDO bootc upgrade" 2>&1)"; rc=$?
  fi
  event "{\"step\": \"update\", \"cycle\": $c, \"rc\": $rc, \"output\": $(printf '%s' "${out: -1500}" | python3 -c 'import json,sys; print(json.dumps(sys.stdin.read()))')}"
  [[ $rc == 0 ]] || { say "update command failed (rc $rc)"; FAIL=1; break; }
  S1="$(collect)"; STAGED="$(jget staged.digest <<<"$S1")"
  if [[ -z "$STAGED" ]]; then say "no staged deployment (no update available) - cycle verifies rollback only"; STAGED="$D0"; fi
  old="$(jget boot_id <<<"$S1")"; t="$(wait_reboot "$old")" || { say "target did not come back"; FAIL=1; break; }
  S2="$(collect)"; check "cycle$c-after-update (${t}s)" "$S2" "$STAGED" protected
  out="$(rsh "$SUDO bootc rollback" 2>&1)"; event "{\"step\": \"rollback\", \"cycle\": $c, \"rc\": $?}"
  old="$(jget boot_id <<<"$S2")"; t="$(wait_reboot "$old")" || { FAIL=1; break; }
  S3="$(collect)"; check "cycle$c-after-rollback (${t}s)" "$S3" "$D0" protected
  out="$(rsh "$SUDO bootc rollback" 2>&1)"; event "{\"step\": \"roll-forward\", \"cycle\": $c, \"rc\": $?}"
  old="$(jget boot_id <<<"$S3")"; t="$(wait_reboot "$old")" || { FAIL=1; break; }
  S4="$(collect)"; check "cycle$c-after-roll-forward (${t}s)" "$S4" "$STAGED" protected
  if [[ $GENERAL == 1 ]]; then
    rsh "$SUDO tgos mode general" >/dev/null 2>&1; event "{\"step\": \"one-shot-general\", \"cycle\": $c, \"rc\": $?}"
    old="$(jget boot_id <<<"$S4")"; t="$(wait_reboot "$old")" || { FAIL=1; break; }
    S5="$(collect)"; check "cycle$c-general-boot (${t}s)" "$S5" "$STAGED" general
    old="$(jget boot_id <<<"$S5")"; t="$(wait_reboot "$old")" || { FAIL=1; break; }
    S6="$(collect)"; check "cycle$c-back-to-protected (${t}s)" "$S6" "$STAGED" protected
  fi
  D0="$STAGED"
done
if [[ $FAIL == 0 ]]; then finish pass "all checks passed"; exit 0; fi
finish fail "at least one check failed (see events)"; exit 1
