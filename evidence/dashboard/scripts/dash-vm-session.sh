#!/usr/bin/env bash
# Prepare dash-fc45 for the local-session test: GUI + polkit packages, redeploy tgos + packaging, tty1 autologin that
# runs session-test.sh once; wait for it and collect the results into evidence/dashboard/vm-session/.
set -uo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
VM=dash-fc45; OUT="$REPO/evidence/dashboard/vm-session"
ssh_() { "$REPO/lab/vm-ssh.sh" "$VM" "$@"; }
mkdir -p "$OUT"
echo "== guest packages (polkit is not in Fedora Cloud; GTK stack for the GUI test)"
ssh_ 'sudo dnf -y -q install polkit gtk4 libadwaita python3-gobject sway grim adwaita-sans-fonts >/tmp/dnf.log 2>&1; echo "dnf exit=$?"; rpm -q polkit gtk4 libadwaita python3-gobject sway grim'
echo "== redeploy tgos + packaging"
"$REPO/lab/deploy-tgos.sh" "$VM" 2>&1 | grep -v 'in the future' | tail -1
tar -C "$REPO/packaging" -cf - dashboard 2>/dev/null | ssh_ 'rm -rf /tmp/pkg && mkdir -p /tmp/pkg && tar -C /tmp/pkg -xf - 2>/dev/null'
ssh_ 'sudo env TGOS_PYTHONPATH=/usr/local/lib/tgos/src TGOS_BIN=/usr/local/bin/tgos bash /tmp/pkg/dashboard/install.sh / && sudo systemctl daemon-reload && sudo systemctl restart polkit && sleep 1 && systemctl is-active polkit'
ssh_ 'pkaction --action-id org.tgos.dashboard.run-tgos --verbose | head -12; sudo journalctl -u polkit -b --no-pager -o cat | grep -iE "rules|error" | tail -4'
ssh_ 'cat > /tmp/games-fixture.yaml; chmod 644 /tmp/games-fixture.yaml' <"$REPO/tests/fixtures/games-fixture.yaml"
ssh_ 'cat > ~/session-test.sh; rm -f ~/session-test.started ~/session-test.log' <"$REPO/evidence/dashboard/scripts/session-test.sh"
ssh_ 'grep -q session-test ~/.bash_profile || printf "%s\n" "if [ \"\$(tty)\" = /dev/tty1 ] && [ -f ~/session-test.sh ] && [ ! -e ~/session-test.started ]; then touch ~/session-test.started; bash ~/session-test.sh > ~/session-test.log 2>&1; fi" >> ~/.bash_profile'
echo "== tty1 autologin for user tgos (test only; removed afterwards)"
ssh_ 'sudo mkdir -p /etc/systemd/system/getty@tty1.service.d && printf "[Service]\nExecStart=\nExecStart=-/sbin/agetty --autologin tgos --noclear %%I \$TERM\n" | sudo tee /etc/systemd/system/getty@tty1.service.d/autologin.conf >/dev/null && sudo systemctl daemon-reload && sudo systemctl restart getty@tty1.service'
for i in $(seq 100); do
  ssh_ 'grep -q SESSION-TEST-DONE ~/session-test.log 2>/dev/null' && break
  sleep 3
done
ssh_ 'loginctl list-sessions --no-legend'
ssh_ 'cat ~/session-test.log' >"$OUT/session-test.log"
ssh_ 'cat ~/gui.log ~/gui-live.log 2>/dev/null' >"$OUT/gui.log"
ssh_ 'cd ~/shots && tar -cf - .' | tar -C "$OUT" -xf -
echo "== cleanup: remove autologin"
ssh_ 'sudo rm -rf /etc/systemd/system/getty@tty1.service.d && sudo systemctl daemon-reload && sudo systemctl restart getty@tty1.service; sed -i "/session-test/d" ~/.bash_profile'
cat "$OUT/session-test.log"
ls -l "$OUT"
