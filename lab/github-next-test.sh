#!/usr/bin/env bash
# A build that is not there yet, looked at as soon as it is (VIRTUAL lab, but GitHub's real registry and the real keys). While GitHub builds it, a PC gets as far as the development PC is:
# version OLD is pinned and the build FIRST runs. Then the newest build is loaded from it with tools/load-dev-build.py and started, and somebody signs in to its desktop.
# This is the least that a build has to do before the development PC gets it (D-425). lab/github-dev-test.sh, with the ways back, comes afterward.
#
#   lab/github-next-test.sh VM OLD FIRST PACKAGE|none NOT...
#
# FIRST and NOT are builds (dev-g1234567); the newest build is the first one at the address that is neither. The last line is RESULT: PASS or FAIL.
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
need python3 skopeo
usage="usage: github-next-test.sh VM OLD FIRST PACKAGE|none NOT..."
VM="${1:?$usage}" OLD="${2:?$usage}" FIRST="${3:?$usage}" PKG="${4:?$usage}"; shift 4; [[ $PKG != none ]] || PKG=
read -r TESTED DEV < <(python3 -I -c 'import json, sys; s = json.load(open(sys.argv[1])); print(s["desktop"], s["dev"]["desktop"])' "$REPO/data/update-source.json")
OUT="$REPO/evidence/edge-cases-1.0/vm/next-build.txt"
gssh() { "$REPO/lab/vm-ssh.sh" "$VM" "$@"; }
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }
expect() { if grep -qE -- "$2" <<<"$1"; then echo "+++ ok: $3"; else echo "+++ FAILED: $3"; fi; }
settled() { gssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1 || true; }
reboot_wait() {
  local old new=""; old=$(gssh 'cat /proc/sys/kernel/random/boot_id')
  gssh 'sudo systemctl reboot' >/dev/null 2>&1 || true
  for _ in $(seq 1 120); do
    sleep 5; new=$(gssh 'cat /proc/sys/kernel/random/boot_id' 2>/dev/null || true)
    [[ -z "$new" || "$new" == "$old" ]] || break
  done
  if [[ -z "$new" || "$new" == "$old" ]]; then echo "+++ FAILED: the PC did not restart. The end of its console:"; tail -c 3000 "$LAB_ROOT/vms/$VM/logs/serial.log" | tr -d '\r' || true; exit 1; fi
  settled
}
state() {
  gssh "set +e; grep -E '^BUILD_ID=' /etc/os-release
    rpm-ostree status --json | python3 -c 'import json, sys
for n, d in enumerate(json.load(sys.stdin)[\"deployments\"]):
    print(f\"--- {n}:\", \" \".join(w for w in (\"booted\", \"staged\", \"pinned\") if d.get(w)) or \"-\", d.get(\"version\"), d.get(\"container-image-reference\"), \"packages:\", *(d.get(\"requested-packages\") or [\"none\"]))'
    echo \"--- greenboot: \$(systemctl is-active greenboot-success.target)\"
    echo \"--- failed units: \$(systemctl --failed --no-legend --plain | cut -d' ' -f1 | xargs)\"
    sudo tgos status >/dev/null 2>&1; echo \"--- tgos status: exit \$? (3 = met on a virtual TPM)\"" 2>&1
}
healthy() { expect "$1" "greenboot: active$" "the start passed its check"; expect "$1" "failed units: $" "no unit failed"; expect "$1" "tgos status: exit 3" "the verdict: met on a virtual TPM"
  grep -q "^--- failed units: $" <<<"$1" || gssh 'systemctl --failed --no-pager; sudo journalctl -b -p warning --no-pager | tail -40' 2>&1 || true; }
quiet() { gssh 'sleep 10; for _ in $(seq 1 240); do s=$(systemctl show -P ActiveState tgos-verity-migrate.service); [[ $(cut -d. -f1 /proc/uptime) -gt 180 && $s == @(inactive|failed) ]] && break; sleep 5; done; echo "tgos-verity-migrate: $s"'; }
load() { local o; o=$(gssh "python3 -I /var/tmp/load-dev-build.py --digest $1 --hold 2>&1; echo rc=\$?"); echo "$o"; expect "$o" "^rc=0\$" "it was loaded"; grep -q "^rc=0$" <<<"$o" || exit 1; }
mkdir -p "${OUT%/*}"
{
step "the PC before: version $OLD"
"$REPO/lab/vm-start.sh" "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1
vm_oom "$VM"; settled
gssh 'sudo systemctl disable --now uupd.timer' >/dev/null 2>&1
if [[ -n "$PKG" ]]; then
  gssh "for _ in 1 2 3 4 5; do sudo rpm-ostree rebase ostree-image-signed:docker://$TESTED:$OLD --install $PKG 2>&1 | tail -3; [[ \${PIPESTATUS[0]} != 0 ]] || break; sleep 30; done"
  reboot_wait
fi
state
step "$FIRST, which runs on the development PC"
gssh 'cat > /var/tmp/load-dev-build.py' <"$REPO/tools/load-dev-build.py"
quiet
load "$(skopeo inspect --no-creds --no-tags --format '{{.Digest}}' "docker://$DEV:${FIRST#dev-}")"
reboot_wait; s=$(state); echo "$s"; expect "$s" "^BUILD_ID=.* $FIRST " "$FIRST runs"; healthy "$s"
step "waiting for the next build"
for _ in $(seq 1 720); do
  IFS=$'\t' read -r DIGEST VERSION BUILD < <(skopeo inspect --no-creds --no-tags "docker://$DEV:latest" 2>/dev/null | python3 -I -c 'import json, sys
d = json.load(sys.stdin); print(d["Digest"], d["Labels"]["org.opencontainers.image.version"], d["Labels"]["org.opencontainers.image.revision"], sep="\t")' 2>/dev/null) || { sleep 10; continue; }
  [[ " $FIRST $* " == *" $BUILD "* ]] || break
  sleep 10
done
[[ -n "$BUILD" && " $FIRST $* " != *" $BUILD "* ]] || { echo "+++ FAILED: no new build came in time (the address has ${BUILD:-nothing})"; exit 1; }
step "the next build: $BUILD $DIGEST $VERSION"
quiet
load "$DIGEST"
reboot_wait; s=$(state); echo "$s"
expect "$s" "^BUILD_ID=.* $BUILD " "$BUILD runs"
expect "$s" "^--- 0: booted .*@$DIGEST packages: ${PKG:-none}\$" "it is held to its digest${PKG:+, with the package $PKG}"
expect "$s" "^--- 1: - .* packages: ${PKG:-none}\$" "$FIRST is the entry after it"
expect "$s" "^--- 2: pinned .*-tgos\.${OLD//./\\.} " "$OLD stays in the boot menu"
healthy "$s"
gssh "sudo coredumpctl -q --no-pager list 2>/dev/null; true"
timeout 300 "$REPO/lab/vm-stop.sh" "$VM" 2>&1 | tail -1
step "somebody signs in"
"$REPO/lab/vm-snapshot.sh" "$VM" create next-build
python3 "$REPO/lab/edge-cases.py" run --installed --from next-build a-first-look-at-a-build 2>&1 && echo "+++ ok: a first look at the desktop" || echo "+++ FAILED: a first look at the desktop"
} 2>&1 | tee "$OUT" || echo "+++ FAILED: the test stopped early (see above)" | tee -a "$OUT"
if grep -q "^+++ FAILED" "$OUT"; then echo "RESULT: FAIL" | tee -a "$OUT"; exit 1; fi
echo "RESULT: PASS ($(grep -c '^+++ ok' "$OUT") checks)" | tee -a "$OUT"
