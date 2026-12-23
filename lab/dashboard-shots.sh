#!/usr/bin/env bash
# Render the security dashboard of a TGOS VM headless and fetch the pictures (VIRTUAL lab).
#
#   lab/dashboard-shots.sh VM OUTDIR        VM: a running TGOS image (lab/vm-start.sh); OUTDIR: receives *.png and capture.txt
#
# In the guest, with the image's own programs only: /etc/tgos/attestation.conf names the lab verifier (port 8080) and its key,
# tgos-attest.service and tgos-status.service are started like the dashboard's buttons do, and tgos-dashboard draws its pages in
# cage, a Wayland compositor without a screen (software rendering), in the light and in the dark colour scheme: four pages of the
# Advanced view (Overview, All checks, Games, Attestation), and the pages Overview and Games of the simple view, which a person sees first.
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
need curl python3
VM="${1:?usage: dashboard-shots.sh VM OUTDIR}"; OUT="${2:?usage: dashboard-shots.sh VM OUTDIR}"
mkdir -p "$OUT"
gssh() { "$REPO/lab/vm-ssh.sh" "$VM" "$@"; }
KEY=$(curl -fs http://127.0.0.1:8080/v1/verifier | python3 -c 'import json,sys; print(json.load(sys.stdin)["public_key"])') || die "no verifier on port 8080"
{
  echo "# dashboard pictures of $VM, $(date -Is) (VIRTUAL lab; lab DEVELOPMENT verifier)"
  gssh "sudo mkdir -p /etc/tgos; sudo tee /etc/tgos/attestation.conf >/dev/null" <<CONF
# written by lab/dashboard-shots.sh: lab verifier
VERIFIER_URL=http://10.0.2.2:8080
VERIFIER_PUBLIC_KEY=$KEY
ALLOW_INSECURE_HTTP=yes
CONF
  gssh 'set +e
    grep -E "^(NAME|VERSION|IMAGE_VERSION|VARIANT_ID)=" /etc/os-release
    echo "tgos $(tgos --version 2>&1 | tail -1); mode: $(grep -o "tgos.mode=[a-z]*" /proc/cmdline)"
    for u in tgos-attest.service tgos-status.service; do
      sudo systemctl start $u; echo "$u: rc=$? result=$(systemctl show -p Result --value $u)"
    done
    ls -l /run/tgos/status.json
    rm -rf ~/shots; mkdir -p ~/shots/light ~/shots/dark ~/shots/simple-light ~/shots/simple-dark
    export XDG_RUNTIME_DIR=/run/user/$(id -u) WLR_BACKENDS=headless WLR_RENDERER=pixman WLR_LIBINPUT_NO_DEVICES=1 GSK_RENDERER=cairo
    timeout 180 dbus-run-session cage -- tgos-dashboard --screenshot ~/shots/light --size 1280x1000 2>&1 | tail -5
    timeout 180 dbus-run-session cage -- tgos-dashboard --screenshot ~/shots/dark --size 1280x1000 --dark 2>&1 | tail -5
    timeout 180 dbus-run-session cage -- tgos-dashboard --view simple --pages overview,games --screenshot ~/shots/simple-light --size 1280x1000 2>&1 | tail -5
    timeout 180 dbus-run-session cage -- tgos-dashboard --view simple --pages overview,games --screenshot ~/shots/simple-dark --size 1280x1000 --dark 2>&1 | tail -5
    find ~/shots -name "*.png" | wc -l'
} 2>&1 | tee "$OUT/capture.txt"
gssh 'tar -C ~/shots -cf - .' | tar -C "$OUT" -xf -
log "pictures in $OUT: $(find "$OUT" -name '*.png' | wc -l)"
