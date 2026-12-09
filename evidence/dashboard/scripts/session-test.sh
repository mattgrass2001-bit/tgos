#!/bin/bash
# Runs INSIDE the tty1 autologin session of the unprivileged user `tgos` on dash-fc45 (a local, active session on
# seat0 - the situation of a desktop user). Exercises the polkit rule, the units and the GUI. Never asks for a password.
echo "== $(date -Is) session properties"
loginctl show-session "$XDG_SESSION_ID" -p Id -p Remote -p Active -p Seat -p Type -p Class -p TTY
id
echo "== polkit decisions for this session (pkcheck; exit 0 = authorized, anything else = not authorized)"
for v in "tgos-status.service start" "tgos-attest.service start" "tgos-status.service stop" "tgos-status.service enable" "chronyd.service restart" "sshd.service start"; do
  set -- $v
  pkcheck --action-id org.freedesktop.systemd1.manage-units --process $$ --detail unit "$1" --detail verb "$2" >/dev/null 2>&1
  echo "pkcheck unit=$1 verb=$2 -> exit $?"
done
echo "== systemctl as the session user (--no-ask-password: a password prompt counts as refusal)"
systemctl start --no-ask-password tgos-status.service; echo "start tgos-status.service -> exit $? (expected 0)"
systemctl stop --no-ask-password tgos-status.service 2>&1; echo "stop tgos-status.service -> exit $? (expected refusal)"
systemctl restart --no-ask-password chronyd.service 2>&1; echo "restart chronyd.service -> exit $? (expected refusal)"
systemctl start --no-ask-password tgos-attest.service; echo "start tgos-attest.service -> exit $? (expected 0)"
cat /run/tgos/attest-last.json
# NOTE: the first run (evidence/dashboard/vm-session/session-test.log) ran this probe with tty1 as controlling terminal,
# so pkexec started its TEXTUAL agent there and waited for a password until the 120 s timeout (nothing ran).
# setsid + </dev/null reproduces a desktop launch without an agent; see pkexec-pkcheck-followup.txt.
echo "== mode switch path as the dashboard runs it (pkexec, no authentication agent in this session -> must be refused)"
setsid python3 - </dev/null <<'PY'
import subprocess, sys
sys.path.insert(0, "/usr/local/lib/tgos/src")
from tgos.dashboard import actions as act
argv = act.mode_command("/usr/local/bin/tgos", "protected", act.mode_helper())
p = subprocess.run(argv, capture_output=True, text=True, timeout=120)
print("argv:", " ".join(argv), "| exit:", p.returncode, "| stderr:", p.stderr.strip()[:300])
print("dashboard message:", act.interpret_mode("protected", act.CommandResult(argv, p.returncode, p.stdout, p.stderr)).message)
PY
echo "== GUI in this session: sway (headless backend) as user $(id -un); dashboard --refresh re-measures through polkit"
export WLR_BACKENDS=headless WLR_RENDERER=pixman WLR_LIBINPUT_NO_DEVICES=1
printf 'output HEADLESS-1 resolution 1280x900 position 0,0\ndefault_border none\n' > ~/sway.conf
sway -c ~/sway.conf > ~/sway.log 2>&1 &
for _ in $(seq 50); do compgen -G "$XDG_RUNTIME_DIR/wayland-?" >/dev/null && break; sleep 0.2; done
export WAYLAND_DISPLAY="$(basename "$(compgen -G "$XDG_RUNTIME_DIR/wayland-?" | head -1)")" GDK_BACKEND=wayland GSK_RENDERER=cairo GTK_A11Y=none
echo "WAYLAND_DISPLAY=$WAYLAND_DISPLAY"
rm -rf ~/shots; mkdir -p ~/shots
before="$(stat -c %Y /run/tgos/status.json)"; sleep 2
tgos-dashboard --refresh --screenshot ~/shots --games /tmp/games-fixture.yaml > ~/gui.log 2>&1; echo "dashboard --screenshot exit=$?"
after="$(stat -c %Y /run/tgos/status.json)"
echo "status.json mtime before=$before after=$after (changed = re-measured by tgos-status.service at the GUI's request)"
grep '\[dashboard\]' ~/gui.log
tgos-dashboard --no-auto-refresh --games /tmp/games-fixture.yaml > ~/gui-live.log 2>&1 &
sleep 8
grim ~/shots/compositor-overview.png; echo "grim exit=$?"
pkill -f tgos.dashboard; pkill -f tgos-dashboard; sleep 1; pkill -x sway
ls -l ~/shots
echo "SESSION-TEST-DONE"
