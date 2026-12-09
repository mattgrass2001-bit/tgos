#!/usr/bin/env bash
# Protected Gaming Mode runtime enforcement on a booted TGOS VM (VIRTUAL lab; round 4: IMG-1, IMG-2, L3, D-008 PM-2).
#
#   lab/image-runtime-checks.sh VM VERIFIER_URL VERIFIER_PUBKEY
#
#     VM               a lab VM booted from a TGOS image (0.1.2 or later), currently in Protected Gaming Mode
#     VERIFIER_URL     the verifier as the GUEST reaches it, e.g. http://10.0.2.2:8091 (QEMU user networking)
#     VERIFIER_PUBKEY  that verifier's Ed25519 public key (base64), pinned for `tgos attest --verifier-key`
#
# Steps (each prints PASS or FAIL; the exit status is non-zero if any step FAILed):
#   0  baseline: protected boot, `tgos status --json` met_on_virtual_tpm with PM-2 pass, remote attestation
#      met_on_virtual_tpm; the runtime files of this boot (boot_id, rawio_holders, the /run/sysctl.d drop-in) and the
#      PCR 8 '[ -f ]' guard events of the General entries (INFO)
#   a  `systemctl mask tgos-protected-hardening.service` + reboot -> `tgos status --json` not_met with PM-2 failing;
#      unmask + reboot -> met_on_virtual_tpm (remote attestation recorded as INFO: an /etc mask is only attester-reported)
#   b  `systemctl restart systemd-sysctl` (what `ujust reisub enable|disable` runs) -> kernel.yama.ptrace_scope stays 1,
#      PM-2 and K-9 pass
#   c  `rpm-ostree kargs --append=systemd.mask=tgos-protected-hardening.service` + reboot -> remote attestation not_met
#      naming K-6, local status not_met naming K-6; `rpm-ostree kargs --delete=...` + reboot -> met_on_virtual_tpm
#   d  `tgos bootentries status` after every reboot: exit 0 (the General entries match the deployments)
#
# The VM is restored after each step (unmask, karg deleted, reboot into a clean protected boot); an interrupted run
# restores the persistent state from its EXIT trap. Nothing here can make the VM unbootable: a mask or a systemd.mask=
# karg only stops the hardening unit. Step c creates two ostree deployments (rpm-ostree kargs), so an older rollback
# deployment is pruned: snapshot the VM first (lab/vm-snapshot.sh) if that rollback matters.
# Raw JSON of every status/attestation goes to $OUT (default evidence/runtime-checks/<VM>-<UTC time>/).
# Every result is VIRTUAL (swtpm vTPM, OVMF, KVM): met_on_virtual_tpm is the best outcome a lab VM can reach.
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
need python3 curl

VM="${1:-}"; URL="${2:-}"; KEY="${3:-}"
[[ -n "$VM" && -n "$URL" && -n "$KEY" ]] || { sed -n '2,30p' "$0"; exit 2; }
case "$VM" in tgos-dev|tgos-iso|bench-fc45|dash-fc45|fc45-generic|fc45-uki)
  [[ "${ALLOW_LEAD_VM:-}" == yes ]] || die "$VM is one of the lead's VMs: set ALLOW_LEAD_VM=yes if you are the lead" ;;
esac
load_vm "$VM"                                  # dies if the VM does not exist
OUT="${OUT:-$REPO/evidence/runtime-checks/$VM-$(date -u +%Y%m%dT%H%M%SZ)}"
mkdir -p "$OUT"
H=tgos-protected-hardening.service
S=tgos-protected-sysctl.service
KARG="systemd.mask=$H"
FAILS=0; RESULTS=()
gssh() { "$REPO/lab/vm-ssh.sh" "$VM" "$@"; }
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }
verdict() {   # verdict LABEL PASS|FAIL TEXT
  echo ">>> $1: $2 - $3"; RESULTS+=("$2  $1: $3"); [[ $2 == PASS ]] || FAILS=$((FAILS + 1))
}
wait_ssh() {
  local t0=$SECONDS
  while (( SECONDS - t0 < $1 )); do gssh true >/dev/null 2>&1 && { echo "ssh up after $((SECONDS - t0))s"; return 0; }; sleep 3; done
  echo "ssh did not come up within $1s"; tail -40 "$(vm_dir "$VM")/logs/serial.log" 2>/dev/null; return 1
}
reboot_wait() {   # reboot, wait for ssh and for the end of the boot (plymouthd, which predates the capability drop, quits)
  # PROVER FIX: a failed ssh (VM still shutting down or not up yet) prints an EMPTY boot_id; the original loop took
  # that as "the boot_id changed" and went on while the VM was down, and it waited at most 120 s after the FIRST ssh
  # success, which can be the old boot if sshd outlives 'sleep 10'. Wait for a NEW, non-empty boot_id instead.
  local bid0 bid t0=$SECONDS
  bid0=$(gssh cat /proc/sys/kernel/random/boot_id 2>/dev/null) || true
  [[ -n "$bid0" ]] || { echo "cannot read the current boot_id before rebooting"; return 1; }
  gssh "sudo systemctl reboot" >/dev/null 2>&1 || true
  while :; do
    bid=$(gssh cat /proc/sys/kernel/random/boot_id 2>/dev/null) || bid=""
    [[ -n "$bid" && "$bid" != "$bid0" ]] && break
    (( SECONDS - t0 < 900 )) || { echo "no new boot within 900s"; tail -40 "$(vm_dir "$VM")/logs/serial.log" 2>/dev/null; return 1; }
    sleep 3
  done
  echo "new boot after $((SECONDS - t0))s (boot_id $bid)"
  echo "boot finished: $(gssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1)"
  # PROVER FIX: PM-2 fails while a process from before the CAP_SYS_RAWIO drop lives; on Bazzite that is plymouthd.
  local t1=$SECONDS
  while gssh "pgrep -x plymouthd" >/dev/null 2>&1; do
    (( SECONDS - t1 < 300 )) || { echo "plymouthd still running after 300s"; return 1; }
    sleep 3
  done
}
status_json() {   # status_json LABEL -> $OUT/status-LABEL.json (exit 1/3 = not met / met on a virtual TPM: no error)
  local rc=0
  gssh "sudo tgos status --json" >"$OUT/status-$1.json" 2>"$OUT/status-$1.err" || rc=$?
  echo "    tgos status exit code $rc"
}
attest_json() {   # attest_json LABEL -> $OUT/attest-LABEL.json
  local flag
  flag=$(gssh "tgos attest --help 2>/dev/null | grep -q -e --allow-insecure-http" && echo --allow-insecure-http || true)
  local rc=0
  gssh "sudo tgos attest --verifier $URL --verifier-key $KEY $flag --json" >"$OUT/attest-$1.json" 2>"$OUT/attest-$1.err" || rc=$?
  echo "    tgos attest exit code $rc (3 = met only on a virtual TPM)"
}
# summarize FILE [CHECK...]: prints "state=<verdict> failing=<ids>" and CHECK=<status> lines, for status or attestation JSON
summarize() {
  python3 - "$@" <<'PY'
import json, sys
path, ids = sys.argv[1], sys.argv[2:]
try:
    raw = open(path).read()
    d = json.loads(raw[raw.index("{"):])
except Exception as exc:                       # noqa: BLE001 - report, never crash the run
    print(f"state=unparseable ({exc})\nfailing=?")
    sys.exit(0)
r = d.get("result", d)
v = (r.get("verdicts") or {}).get("eac_linux_v2_platform_requirements") or r.get("verdict") or {}
checks = {c.get("id"): c for c in r.get("checks", []) if isinstance(c, dict)}
print(f"state={v.get('state')}")
print(f"failing={','.join(v.get('failing') or []) or '-'}")
for i in ids:
    c = checks.get(i) or {}
    print(f"{i}={c.get('status')} :: {str(c.get('detail'))[:400]}")
PY
}
field() { sed -n "s/^$1=\([^ ]*\).*/\1/p"; }          # field NAME < summarize output
facts() {   # what this boot looks like (INFO)
  gssh 'set +e
    echo "cmdline: ...$(tail -c 220 /proc/cmdline)"
    echo "PID 1 CapBnd $(awk "/^CapBnd/ {print \$2}" /proc/1/status); usermodehelper/bset $(sudo cat /proc/sys/kernel/usermodehelper/bset | tr "\t\n" "  ")"
    for u in '"$H $S"'; do echo "$u: is-enabled=$(systemctl is-enabled $u 2>&1) $(systemctl show -p LoadState -p ActiveState -p Result -p ExecMainStartTimestampMonotonic $u | tr "\n" " ")"; done
    echo "ptrace_scope=$(cat /proc/sys/kernel/yama/ptrace_scope) dmesg_restrict=$(cat /proc/sys/kernel/dmesg_restrict) ldisc_autoload=$(cat /proc/sys/dev/tty/ldisc_autoload)"
    sudo python3 -I -c "
import json
bid = open(\"/proc/sys/kernel/random/boot_id\").read().strip()
for f in (\"/run/tgos/protected-hardening.json\", \"/run/tgos/protected-sysctl.json\"):
    try:
        d = json.load(open(f))
    except OSError as e:
        print(f, \"-\", e.strerror); continue
    print(f, \"result\", d.get(\"result\"), \"| boot_id\", \"this boot\" if d.get(\"boot_id\") == bid else d.get(\"boot_id\"),
          \"| rawio_holders\", d.get(\"rawio_holders\", \"(n/a)\") if \"hardening\" in f else d.get(\"sysctl_d\"))"
    echo "/run/sysctl.d/99-tgos-protected.conf: $(grep -v "^#" /run/sysctl.d/99-tgos-protected.conf 2>/dev/null | tr "\n" " " || echo absent)"' 2>&1 | sed 's/^/    /' || true
}
bootentries_check() {   # step d after every reboot
  local out rc=0
  out=$(gssh "sudo tgos bootentries status" 2>&1) || rc=$?
  echo "$out" | sed 's/^/    /'
  if [[ $rc == 0 ]]; then verdict "d ($1)" PASS "tgos bootentries status: up to date (exit 0)"
  else verdict "d ($1)" FAIL "tgos bootentries status exit $rc"; fi
}
protected_now() { gssh "grep -qE '(^| )tgos\.mode=protected( |\$)' /proc/cmdline"; }

# --- restore on any exit -----------------------------------------------------------------------------------------
MASKED=0; KARG_ADDED=0
restore() {
  # PROVER FIX: the original cleared MASKED/KARG_ADDED even when ssh or the command failed (e.g. interrupted while
  # the VM was rebooting), leaving the VM masked or with the karg. Wait for ssh, use idempotent commands, keep the
  # flag (and say so) if a command fails.
  local need_reboot=0
  (( MASKED || KARG_ADDED )) || return 1
  wait_ssh 900 || { echo "[restore] VM unreachable: restore by hand (systemctl unmask $H; rpm-ostree kargs --delete-if-present=$KARG)"; return 1; }
  if (( MASKED )); then
    echo "[restore] systemctl unmask $H"
    if gssh "sudo systemctl unmask $H" 2>&1 | sed 's/^/    /'; then MASKED=0; need_reboot=1
    else echo "[restore] unmask FAILED: restore by hand"; fi
  fi
  if (( KARG_ADDED )); then
    echo "[restore] rpm-ostree kargs --delete-if-present=$KARG"
    if gssh "sudo rpm-ostree kargs --delete-if-present=$KARG" 2>&1 | tail -2 | sed 's/^/    /'; then KARG_ADDED=0; need_reboot=1
    else echo "[restore] karg removal FAILED: restore by hand"; fi
  fi
  return $(( need_reboot ? 0 : 1 ))
}
on_exit() {
  local rc=$?
  if restore; then echo "[restore] persistent state restored; rebooting into a clean protected boot"; reboot_wait || true; fi
  step "summary ($VM, raw JSON in $OUT)"
  printf '%s\n' "${RESULTS[@]}"
  echo "FAILED steps: $FAILS"
  (( FAILS == 0 && rc == 0 )) || exit 1
}
trap on_exit EXIT
trap 'echo "interrupted"; exit 130' INT TERM

# --- 0. baseline -------------------------------------------------------------------------------------------------
step "0. baseline: $VM"
gssh 'grep -E "^(PRETTY_NAME|IMAGE_VERSION)=" /etc/os-release; tgos --version 2>&1 | head -1; sudo rpm-ostree status 2>&1 | head -20' 2>&1 | sed 's/^/    /' || true
gssh "test -f /usr/lib/bootc/kargs.d/10-tgos-protected.toml" || die "$VM does not run a TGOS deployment"
gssh "systemctl is-enabled $H >/dev/null 2>&1; [ \"\$(systemctl is-enabled $H 2>&1)\" != masked ]" || die "$H is already masked on $VM: unmask it and reboot first"
gssh "grep -qw '$KARG' /proc/cmdline" && die "$VM already boots with $KARG: delete it (rpm-ostree kargs --delete) and reboot first"
protected_now || die "$VM is not booted in Protected Gaming Mode (no tgos.mode=protected)"
# PROVER FIX: rpm-ostree kargs (step c) acts on a pending deployment if there is one: step c would then also boot an
# unrelated update. Refuse a VM with a staged/pending deployment.
gssh "rpm-ostree status --json" 2>/dev/null | python3 -c 'import json,sys; d=json.load(sys.stdin); sys.exit(1 if any(x.get("staged") or (not x.get("booted") and x is d["deployments"][0]) for x in d.get("deployments", [])) else 0)' \
  || die "$VM has a staged or pending deployment: boot it (or rpm-ostree cleanup -p) first"
facts
echo "    PCR 8 GRUB events of custom.cfg (L3: '[ -f <kernel> ]' guard before each General menuentry; no PCR 9 file event for it):"
gssh "sudo python3 -I -c '
import sys; sys.path.insert(0, \"/usr/lib/tgos/src\")
from tgos.eventlog import tcg
log = tcg.parse(open(\"/sys/kernel/security/tpm0/binary_bios_measurements\", \"rb\").read())
on = False
for e in log.events:
    t = e.data.rstrip(bytes(1)).decode(\"utf-8\", \"replace\")
    if \"custom.cfg\" in t: on = True
    if on and e.pcr in (8, 9) and not t.startswith((\"kernel_cmdline\",)):
        print(\"      #%d PCR%d %s\" % (e.index, e.pcr, t.split(chr(10))[0][:150]))
    if on and t.startswith(\"grub_cmd: linux \"): break
'" 2>&1 || true
status_json baseline; s=$(summarize "$OUT/status-baseline.json" PM-2 K-9); echo "$s" | sed 's/^/    /'
attest_json baseline; a=$(summarize "$OUT/attest-baseline.json" PM-2 K-6); echo "$a" | sed 's/^/    /'
if [[ $(field state <<<"$s") == met_on_virtual_tpm && $(field PM-2 <<<"$s") == pass && $(field state <<<"$a") == met_on_virtual_tpm ]]; then
  verdict "0 baseline" PASS "local met_on_virtual_tpm with PM-2 pass, remote met_on_virtual_tpm"
else
  verdict "0 baseline" FAIL "local $(field state <<<"$s") (PM-2 $(field PM-2 <<<"$s")), remote $(field state <<<"$a"): later steps are not interpretable"
  exit 1
fi
bootentries_check baseline

# --- a. systemctl mask -------------------------------------------------------------------------------------------
step "a1. systemctl mask $H + reboot"
MASKED=1   # PROVER FIX: set BEFORE the command, so that an interrupt in between still restores (unmask is idempotent)
gssh "sudo systemctl mask $H" 2>&1 | sed 's/^/    /'
reboot_wait || { verdict "a1 masked" FAIL "VM did not come back"; exit 1; }
facts
status_json a-masked; s=$(summarize "$OUT/status-a-masked.json" PM-2); echo "$s" | sed 's/^/    /'
attest_json a-masked; a=$(summarize "$OUT/attest-a-masked.json" PM-2 K-6); echo "$a" | sed 's/^/    /'
echo "    (INFO: remote result $(field state <<<"$a"), PM-2 $(field PM-2 <<<"$a"): an /etc mask is never measured; the agent's report is attester-reported)"
# PROVER FIX: a masked unit also fails PM-2 through the missing result file, PID 1's CapBnd and the live holders, so
# "PM-2 fail" alone does not show that the MASK is detected; require the PM-2 detail to name it.
if [[ $(field state <<<"$s") == not_met && $(field PM-2 <<<"$s") == fail ]] && grep -q PM-2 <<<"$(field failing <<<"$s")" \
   && python3 - "$OUT/status-a-masked.json" "$H" <<'PY'
import json, sys
raw = open(sys.argv[1]).read()
d = json.loads(raw[raw.index("{"):])
pm2 = next((c for c in d.get("checks", []) if c.get("id") == "PM-2"), {})
fails = (pm2.get("evidence") or {}).get("failures") or []
sys.exit(0 if any(f"{sys.argv[2]} is masked" in str(f) for f in fails) else 1)
PY
then
  verdict "a1 masked" PASS "local not_met with PM-2 failing and naming the mask"
else
  verdict "a1 masked" FAIL "local $(field state <<<"$s"), failing $(field failing <<<"$s"), PM-2 $(field PM-2 <<<"$s")"
fi
bootentries_check a-masked
step "a2. systemctl unmask $H + reboot"
gssh "sudo systemctl unmask $H" 2>&1 | sed 's/^/    /' && MASKED=0   # PROVER FIX: keep the flag if unmask failed
reboot_wait || { verdict "a2 unmasked" FAIL "VM did not come back"; exit 1; }
facts
status_json a-unmasked; s=$(summarize "$OUT/status-a-unmasked.json" PM-2); echo "$s" | sed 's/^/    /'
attest_json a-unmasked; a=$(summarize "$OUT/attest-a-unmasked.json" PM-2); echo "$a" | sed 's/^/    /'
if [[ $(field state <<<"$s") == met_on_virtual_tpm && $(field PM-2 <<<"$s") == pass ]]; then
  verdict "a2 unmasked" PASS "local met_on_virtual_tpm with PM-2 pass (remote: $(field state <<<"$a"))"
else
  verdict "a2 unmasked" FAIL "local $(field state <<<"$s"), PM-2 $(field PM-2 <<<"$s") (remote: $(field state <<<"$a"))"
fi
bootentries_check a-unmasked

# --- b. systemctl restart systemd-sysctl --------------------------------------------------------------------------
step "b. systemctl restart systemd-sysctl (ujust reisub's command)"
before=$(gssh "systemctl show -p ExecMainStartTimestampMonotonic --value $S")
gssh "sudo systemctl restart systemd-sysctl.service; echo restart rc=\$?" 2>&1 | sed 's/^/    /'
sleep 2
after=$(gssh "systemctl show -p ExecMainStartTimestampMonotonic --value $S")
pt=$(gssh "cat /proc/sys/kernel/yama/ptrace_scope")
echo "    $S ExecMainStartTimestampMonotonic before=$before after=$after ($([[ "$before" != "$after" ]] && echo "re-ran (PartOf=)" || echo "NOT re-run"))"
echo "    kernel.yama.ptrace_scope now: $pt"
facts
status_json b-sysctl; s=$(summarize "$OUT/status-b-sysctl.json" PM-2 K-9); echo "$s" | sed 's/^/    /'
if [[ $pt == 1 && $(field PM-2 <<<"$s") == pass && $(field K-9 <<<"$s") == pass ]]; then
  verdict "b sysctl restart" PASS "ptrace_scope stays 1, PM-2 pass, K-9 pass (verdict $(field state <<<"$s"))"
else
  verdict "b sysctl restart" FAIL "ptrace_scope=$pt, PM-2 $(field PM-2 <<<"$s"), K-9 $(field K-9 <<<"$s")"
  gssh "sudo systemctl restart $S" >/dev/null 2>&1 || true        # restore the measured values for the next step
fi

# --- c. systemd.mask= on the measured command line ----------------------------------------------------------------
step "c1. rpm-ostree kargs --append=$KARG + reboot"
KARG_ADDED=1   # PROVER FIX: before the (slow) append, so that an interrupt during it still restores (delete-if-present)
gssh "sudo rpm-ostree kargs --append=$KARG 2>&1 | tail -3; echo rc=\${PIPESTATUS[0]}" 2>&1 | sed 's/^/    /'
reboot_wait || { verdict "c1 karg" FAIL "VM did not come back"; exit 1; }
gssh "grep -qw '$KARG' /proc/cmdline" && echo "    booted with $KARG" || echo "    WARNING: $KARG is not on /proc/cmdline"
facts
attest_json c-karg; a=$(summarize "$OUT/attest-c-karg.json" K-6 PM-2); echo "$a" | sed 's/^/    /'
status_json c-karg; s=$(summarize "$OUT/status-c-karg.json" K-6 PM-2); echo "$s" | sed 's/^/    /'
if [[ $(field state <<<"$a") == not_met && $(field K-6 <<<"$a") == fail ]] && grep -q K-6 <<<"$(field failing <<<"$a")"; then
  verdict "c1 karg remote" PASS "remote attestation not_met naming K-6"
else
  verdict "c1 karg remote" FAIL "remote $(field state <<<"$a"), failing $(field failing <<<"$a"), K-6 $(field K-6 <<<"$a")"
fi
if [[ $(field state <<<"$s") == not_met && $(field K-6 <<<"$s") == fail ]] && grep -q K-6 <<<"$(field failing <<<"$s")"; then
  verdict "c1 karg local" PASS "local status not_met naming K-6 (PM-2 $(field PM-2 <<<"$s"))"
else
  verdict "c1 karg local" FAIL "local $(field state <<<"$s"), failing $(field failing <<<"$s"), K-6 $(field K-6 <<<"$s")"
fi
bootentries_check c-karg
step "c2. rpm-ostree kargs --delete=$KARG + reboot"
gssh "sudo rpm-ostree kargs --delete-if-present=$KARG 2>&1 | tail -3; echo rc=\${PIPESTATUS[0]}" 2>&1 | sed 's/^/    /' \
  && KARG_ADDED=0
reboot_wait || { verdict "c2 karg deleted" FAIL "VM did not come back"; exit 1; }
gssh "grep -qw '$KARG' /proc/cmdline" && echo "    WARNING: still booted with $KARG"
attest_json c-clean; a=$(summarize "$OUT/attest-c-clean.json" K-6); echo "$a" | sed 's/^/    /'
status_json c-clean; s=$(summarize "$OUT/status-c-clean.json" K-6 PM-2); echo "$s" | sed 's/^/    /'
if [[ $(field state <<<"$a") == met_on_virtual_tpm && $(field state <<<"$s") == met_on_virtual_tpm ]]; then
  verdict "c2 karg deleted" PASS "remote and local met_on_virtual_tpm"
else
  verdict "c2 karg deleted" FAIL "remote $(field state <<<"$a") (failing $(field failing <<<"$a")), local $(field state <<<"$s") (failing $(field failing <<<"$s"))"
fi
bootentries_check c-clean
protected_now || verdict "end state" FAIL "$VM is not in Protected Gaming Mode at the end"
