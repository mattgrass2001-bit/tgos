#!/usr/bin/env bash
# Prover (round 4): lab/image-runtime-checks.sh reboot_wait() against a SIMULATED guest (no VM is touched).
# The fake gssh models a reboot whose shutdown keeps sshd answering for a while (as a slow ostree-finalize-staged
# shutdown can), then refuses connections while the VM is down, then answers from the new boot. sleep is a no-op and
# every gssh call advances a simulated clock (kept in a file: reboot_wait calls gssh inside $(...) subshells).
# Compares the ORIGINAL function with the prover's copy. usage: bash reboot_wait_sim.sh <original> <fixed>
set -u
extract() { sed -n '/^wait_ssh() {/,/^}/p; /^reboot_wait() {/,/^}/p' "$1"; }
run() {   # run SCRIPT LABEL
  (
    VM=sim
    CLOCK=$(mktemp); echo 0 >"$CLOCK"
    OLD=11111111-old; NEW=22222222-new
    sleep() { :; }
    vm_dir() { echo /nonexistent; }
    # guest timeline (one step per gssh call): 1-5 old boot, sshd still answering after 'systemctl reboot';
    # 6-30 VM down (ssh fails); 31+ new boot, plymouthd alive until step 40; give up after 400 steps
    gssh() {
      local s; s=$(( $(cat "$CLOCK") + 1 )); echo "$s" >"$CLOCK"
      (( s > 400 )) && { echo "SIMULATION LIMIT" >&2; return 255; }
      if (( s <= 5 )); then [[ "$*" == *boot_id* ]] && echo "$OLD"; return 0; fi
      if (( s <= 30 )); then return 255; fi
      case "$*" in
        *boot_id*) echo "$NEW" ;;
        *is-system-running*) echo running ;;
        *pgrep*) (( s < 40 )) ;;
        *) return 0 ;;
      esac
    }
    eval "$(extract "$1")"
    tmp=$(mktemp)
    timeout 60 true                       # (no-op: keeps the shape of the original call sequence obvious)
    reboot_wait >"$tmp" 2>&1; rc=$?
    s=$(cat "$CLOCK")
    echo "== $2: reboot_wait rc=$rc, returned at simulated step $s (VM down during steps 6-30, new boot from 31, plymouthd until 40)"
    sed 's/^/   /' "$tmp"; rm -f "$tmp" "$CLOCK"
    if (( s <= 30 )); then echo "   -> RETURNED WHILE THE VM WAS DOWN: the next status/attest calls fail (state=unparseable)"; fi
    if (( s > 30 && s < 40 )); then echo "   -> returned while plymouthd (a pre-drop CAP_SYS_RAWIO holder) still runs: PM-2 fails"; fi
  )
}
run "$1" "original lab/image-runtime-checks.sh"
run "$2" "prover's fixed copy"
