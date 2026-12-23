#!/usr/bin/env bash
# HANDOFF-0.1.8 step 9 (VIRTUAL): the daily update of a 0.1.7 system that has a package layered with `rpm-ostree install`.
# Such a system is "incompatible" for bootc, so uupd (started by its timer) takes `rpm-ostree upgrade` (E-069 on the real PC). Here it follows the lab
# registry's tag `stable`, signed with the lab update key, from 0.1.7 to VERSION; then `stable` goes back to 0.1.7 and uupd runs once more.
#
#   lab/layered-update-test.sh VERSION [PACKAGE [TAKEBACK]]      (VM tgos-dev from snapshot m6-protected-0.1.7; default PACKAGE cowsay)
#
# TAKEBACK (KI-09, D-088): a tag of the lab registry that holds a take-back image dated no earlier than VERSION, such as 0.1.7-floor from lab/takeback-image.sh. After the
# refused step, `stable` goes to it, uupd runs once more as its timer starts it, and the VM restarts into it if it was loaded. It ran once in the lab on 2026-12-15 (E-200, VIRTUAL: the take-back was loaded and started).
# Only for VERSION up to 0.1.10: a later one removes a take-back image with a lower number than its own (D-304), as takeback-image.sh makes them. A real take-back has a higher number.
#
# The 0.1.7 image is the lab's own build of v0.1.7 (localhost/tgos:dev); it is pushed signed as registry tgos:0.1.7. The timer is moved by a runtime drop-in
# (/run, gone at the next start; OnActiveSec=30s, RandomizedDelaySec=0) so that it fires 30 s later: uupd.service then runs exactly as its timer starts it. Evidence: evidence/M5/VERSION/layered-update/, with TAKEBACK evidence/M5/VERSION/layered-update-TAKEBACK/.
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
need skopeo podman python3 curl
VER="${1:?VERSION}"; PKG="${2:-cowsay}"; TAKEBACK="${3:-}"; VM=tgos-dev; REG=registry.tgos.lab:5000; KEYS="$LAB_KEYS/image-signing"
EV="$REPO/evidence/M5/$VER/layered-update${TAKEBACK:+-$TAKEBACK}"; mkdir -p "$EV"   # a take-back run keeps the records of the run without one (E-145)
gssh() { "$REPO/lab/vm-ssh.sh" "$VM" "$@"; }
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }
boot_id() { gssh 'cat /proc/sys/kernel/random/boot_id' 2>/dev/null || true; }
reboot_wait() {   # reboot_wait : restart the guest and wait for the new start to finish (a failed command here must not end the test)
  local old; old=$(boot_id); gssh 'sudo systemctl reboot' >/dev/null 2>&1 || true
  for _ in $(seq 120); do sleep 5; local new; new=$(boot_id); [[ -n "$new" && "$new" != "$old" ]] && break; done
  echo "system state: $(gssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1)"
}
stable_to() {     # stable_to TAG : the lab registry's tgos:stable becomes the image of tgos:TAG (same digest, so the same signature applies)
  skopeo copy --quiet --src-tls-verify=false --dest-tls-verify=false --preserve-digests "docker://$REG/tgos:$1" "docker://$REG/tgos:stable"
  echo "tgos:stable now $(skopeo inspect --tls-verify=false "docker://$REG/tgos:stable" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["Labels"].get("org.opencontainers.image.version"), d["Digest"])')"
}
timer_now() {     # timer_now : let uupd.timer start uupd.service 30 s from now, and wait until that run has finished
  gssh 'sudo bash -s' <<'IN'
set -e
mkdir -p /run/systemd/system/uupd.timer.d
printf '[Timer]\nOnActiveSec=30s\nRandomizedDelaySec=0\nAccuracySec=1s\n' > /run/systemd/system/uupd.timer.d/50-lab-now.conf
systemctl daemon-reload; systemctl restart uupd.timer
echo "uupd.timer: $(systemctl show uupd.timer -p NextElapseUSecMonotonic --value) (monotonic); drop-in /run/systemd/system/uupd.timer.d/50-lab-now.conf"
since=$(date '+%F %T'); echo "$since" > /run/lab-uupd-since
for i in $(seq 120); do sleep 5; journalctl -u uupd.service -S "$since" -o cat --no-pager | grep -q 'Starting uupd.service' && break; done
echo "uupd.service started: $(journalctl -u uupd.service -S "$since" -o short-iso --no-pager | grep -m1 'Starting uupd' | cut -c1-25)"
for i in $(seq 720); do sleep 5; s=$(systemctl show uupd.service -p ActiveState --value); [ "$s" = inactive ] || [ "$s" = failed ] && break; done
echo "uupd.service now: $(systemctl show uupd.service -p ActiveState -p Result --value | tr '\n' ' ')"
rm -f /run/systemd/system/uupd.timer.d/50-lab-now.conf; systemctl daemon-reload
echo "--- journalctl -u uupd.service (this run; uupd's own lines of its Homebrew, Flatpak and Distrobox modules and each 'Fetching layer' line left out)"
journalctl -u uupd.service -S "$since" -o short-iso --no-pager | grep -vE '"module":"(brew|flatpak|distrobox)"|Fetching layer' | cut -c1-400
echo "--- layers fetched: $(journalctl -u uupd.service -S "$since" -o cat --no-pager | grep -c 'Fetching layer')"
IN
}
status() { gssh 'sudo rpm-ostree status 2>&1 | head -40' || true; }

{
step "the lab registry: tgos:0.1.7 (the lab's v0.1.7 build), signed with the lab update key; tgos:stable = tgos:0.1.7"
src=localhost/tgos:dev
[[ "$(podman image inspect "$src" --format '{{ index .Labels "io.tgos.version" }}')" == 0.1.7 ]] || die "$src is not 0.1.7"
skopeo copy --quiet --dest-tls-verify=false --dest-compress-format zstd --dest-compress-level 3 \
  --sign-by-sigstore-private-key "$KEYS/tgos-lab-updates.private" --sign-passphrase-file "$KEYS/tgos-lab-updates.pass" "containers-storage:$src" "docker://$REG/tgos:0.1.7"
stable_to 0.1.7
skopeo inspect --tls-verify=false "docker://$REG/tgos:$VER" >/dev/null || die "no tgos:$VER in the lab registry (lab/release-build.sh publishes it)"
if [[ -n "$TAKEBACK" ]]; then
  [[ "$(printf '%s\n' "$VER" 0.1.10 | sort -V | tail -1)" == 0.1.10 ]] || die "$VER takes no version with a lower number by itself (D-304), so $TAKEBACK would not stay"
  skopeo inspect --tls-verify=false "docker://$REG/tgos:$TAKEBACK" >/dev/null || die "no tgos:$TAKEBACK in the lab registry (lab/takeback-image.sh makes it)"
  for t in 0.1.7 "$VER" "$TAKEBACK"; do echo "tgos:$t dated $(skopeo inspect --tls-verify=false --format '{{.Created.UTC.Format "2006-01-02T15:04:05Z"}}' "docker://$REG/tgos:$t")"; done
fi

step "tgos-dev from m6-protected-0.1.7; the lab registry trusted (image-update-test.sh guest-trust); then following $REG/tgos:stable"
"$REPO/lab/vm-stop.sh" "$VM" --force >/dev/null 2>&1 || true
"$REPO/lab/vm-snapshot.sh" "$VM" revert m6-protected-0.1.7 2>&1 | tail -1
"$REPO/lab/vm-start.sh" "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1
gssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
VM=$VM "$REPO/lab/image-update-test.sh" guest-trust 2>&1 | tail -3
gssh "sudo bootc switch --enforce-container-sigpolicy $REG/tgos:stable" 2>&1 | tail -3
reboot_wait; status

step "rpm-ostree install $PKG (a package the image does not hold), then a restart"
gssh "rpm -q $PKG; sudo rpm-ostree install $PKG" 2>&1 | tail -6 || true
reboot_wait; status; gssh "rpm -q $PKG; command -v $PKG" 2>&1 || true
echo "--- bootc upgrade --check (bootc refuses a system with local rpm-ostree changes):"; gssh "sudo bootc upgrade --check" 2>&1 | tail -2 || true

step "tgos:stable -> $VER in the lab registry; the daily update as uupd.timer starts it"
stable_to "$VER"
timer_now
status

step "the restart into the update"
reboot_wait; status
gssh "rpm -q $PKG; command -v $PKG; grep -E '^IMAGE_VERSION=' /etc/os-release" 2>&1 || true
gssh 'ls -l /usr/lib/greenboot/green.d/50-tgos-failed-updates; journalctl -b -o short-iso --no-pager | grep -E "50-tgos-failed-updates|greenboot" | tail -6' 2>&1 || true
key=$(curl -fs http://127.0.0.1:8080/v1/verifier | python3 -c 'import json,sys; print(json.load(sys.stdin)["public_key"])')
rc=0; gssh "sudo tgos status --json" > "$EV/status.json" 2>&1 || rc=$?; echo "tgos status rc=$rc: $(python3 -c 'import json,sys; t=open(sys.argv[1]).read(); print(json.loads(t[t.index("{"):])["verdict"]["state"])' "$EV/status.json")"
rc=0; gssh "sudo tgos attest --verifier http://10.0.2.2:8080 --verifier-key $key --allow-insecure-http --json" > "$EV/attest.json" 2>&1 || rc=$?
echo "tgos attest rc=$rc: $(python3 -c 'import json,sys; t=open(sys.argv[1]).read(); d=json.loads(t[t.index("{"):]); r=d["result"]; print(r["verdicts"]["eac_linux_v2_platform_requirements"]["state"], d.get("agent_check"), r["boot"]["mode"])' "$EV/attest.json")"

step "tgos:stable back to 0.1.7 (section 7, risk 3); uupd once more as its timer starts it; no restart"
stable_to 0.1.7
timer_now
status

if [[ -n "$TAKEBACK" ]]; then
  step "tgos:stable -> $TAKEBACK, a take-back dated no earlier than $VER (KI-09, D-088); uupd as its timer starts it"
  # The refused runs above can leave uupd.service failed and at systemd's start limit; on a real PC the next day's run starts afresh. Here that is reset-failed.
  gssh 'sudo systemctl reset-failed uupd.service; systemctl show uupd.service -p ActiveState -p Result --value | tr "\n" " "' 2>&1 || true; echo
  stable_to "$TAKEBACK"
  timer_now
  status
  echo "--- loaded: $(gssh "sudo rpm-ostree status --json" 2>/dev/null | python3 -c 'import json,sys; d=json.load(sys.stdin)["deployments"]; print(" | ".join(("*" if x.get("booted") else "") + str(x.get("version")) + ("" if x.get("booted") else " (staged)" if x.get("staged") else "") for x in d))' 2>&1)"

  step "the restart into the take-back"
  reboot_wait; status
  gssh "rpm -q $PKG; command -v $PKG; grep -E '^IMAGE_VERSION=' /etc/os-release" 2>&1 || true
  rc=0; gssh "sudo tgos status --json" > "$EV/status-takeback.json" 2>&1 || rc=$?; echo "tgos status rc=$rc: $(python3 -c 'import json,sys; t=open(sys.argv[1]).read(); print(json.loads(t[t.index("{"):])["verdict"]["state"])' "$EV/status-takeback.json" 2>&1)"
fi
"$REPO/lab/vm-stop.sh" "$VM" 2>&1 | tail -1
} 2>&1 | tee "$EV/layered-update.txt"
