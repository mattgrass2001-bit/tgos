# What `tgos status` says about the two units while the base's own systemd runs them, with stand-ins for the two programs (E-924): ../real-systemd/boot.sh FOLDER states.sh
D=/run/systemd/system; P=/usr/libexec/tgos; K=tgos-kernel-guards.service L=tgos-devices-while-locked.service
for u in $K $L; do mkdir -p $D/$u.d; printf '[Unit]\nDefaultDependencies=no\nConditionPathExists=\n[Service]\nTimeoutStartSec=4\n' >$D/$u.d/10-alone.conf; done     # the kernel here knows no USB; 30 s and 45 s in the image
program() { printf '#!/usr/bin/bash\n%s\n' "$2" >$P/$1; chmod 755 $P/$1; }
say() {
  echo "== $1"; PYTHONPATH=/usr/lib/tgos-try/src /usr/bin/python3 -c '
from tgos.status import guards
g = guards.read_linux()
for unit, st in g.units.items(): print("  systemd:", unit, " ".join(f"{k}={v}" for k, v in st.items()))
print("  error:", g.error) if g.error else None
print("\n".join("  " + x for x in guards.text_lines(g)) or "  tgos status: nothing")'; }
systemctl --version | head -1; systemctl daemon-reload
say "neither was started"
program tgos-kernel-guards 'exit 0'; program tgos-devices-while-locked $'[[ $1 == release ]] && exit 0; exec python3 -c "import os, socket, time; socket.socket(1, 2).sendto(b\'READY=1\', os.environ[\'NOTIFY_SOCKET\']); time.sleep(1000)"'
systemctl start $K $L; say "both work"
systemctl mask $K $L 2>&1; say "masked while they run: they are on until the restart"
systemctl stop $K $L; say "masked"
systemctl unmask $K $L 2>&1
program tgos-kernel-guards 'exit 1'; program tgos-devices-while-locked '[[ $1 == release ]] && exit 0; exit 1'
systemctl start $K 2>&1; systemctl start --no-block $L; sleep 6; say "both fail at every try"
program tgos-kernel-guards 'exec sleep 1000'; systemctl stop $L; program tgos-devices-while-locked '[[ $1 == release ]] && exit 0; exec sleep 1000'
systemctl start --no-block $K $L; sleep 1; say "both hang, at their first try"
sleep 6; say "both hang, after their time"
systemctl stop $L; rm $D/*/10-alone.conf /usr/lib/systemd/system/$K /usr/lib/systemd/system/$L; rm -r $D/*.service.d; systemctl daemon-reload; systemctl reset-failed; say "a system without them"
