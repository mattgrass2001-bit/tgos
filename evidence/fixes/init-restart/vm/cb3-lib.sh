# Helpers for the lab cases on dev's head cb3eb86 (sourced by cb3-*.sh after lab/lib.sh; they need VM, EV, CX).
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }
vssh() { timeout ${VT:-300} lab/vm-ssh.sh "$VM" "$@"; }
bootid() { timeout 20 lab/vm-ssh.sh "$VM" 'cat /proc/sys/kernel/random/boot_id' 2>/dev/null; }
serial() { echo "$(vm_dir $VM)/logs/serial.log"; }
mark() { stat -c %s "$(serial)"; }
console_since() { tail -c +$(( $1 + 1 )) "$(serial)" | sed 's/\x1b\[[0-9;?]*[A-Za-z]//g; s/\x1b\][^\x1b\x07]*\(\x07\|\x1b\\\)//g' | tr -d '\r'; }
shot() { python3 lab/vm-display.py "$VM" shot "$1" 2>&1 | tail -1; }
qmp() { python3 -I - "$(vm_dir $VM)/run/qmp.sock" "$@" <<'PY'
import json, socket, sys
s = socket.socket(socket.AF_UNIX); s.connect(sys.argv[1]); f = s.makefile("rw"); f.readline()
def cmd(c):
    f.write(json.dumps({"execute": c}) + "\n"); f.flush()
    while True:
        r = json.loads(f.readline())
        if "return" in r or "error" in r: return r
cmd("qmp_capabilities")
for c in sys.argv[2:]: print(f"{c}: {json.dumps(cmd(c))[:100]}")
PY
}
# new_boot OLD-ID SECONDS: wait until ssh answers from another boot; prints "boot id, uptime"
new_boot() { local t=$SECONDS o; while (( SECONDS - t < $2 )); do
    o=$(timeout 20 lab/vm-ssh.sh "$VM" 'echo "$(cat /proc/sys/kernel/random/boot_id) $(cut -d" " -f1 /proc/uptime)"' 2>/dev/null)
    [[ -n $o && ${o%% *} != "$1" ]] && { echo "$o"; return 0; }; sleep 2; done; return 1; }
# restart LABEL [NEXT_ENTRY]: a clean reboot (into NEXT_ENTRY once, if given); waits for the new start and for it to settle
restart() { local b0 m n; b0=$(bootid); m=$(mark); [[ -n $b0 ]] || { echo "!! $1: no boot id before the restart"; return 1; }
  [[ $# -gt 1 ]] && vssh "sudo mount -o remount,rw /boot && sudo grub2-editenv - set next_entry=$2; sudo mount -o remount,ro /boot" >/dev/null 2>&1
  vssh 'sudo systemctl reboot' >/dev/null 2>&1
  if n=$(new_boot "$b0" 600); then echo "$1: a new start answered: ${n#* } s of uptime (boot ${n%% *})"; vssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
    console_since $m >$EV/$1-console.txt; return 0; fi
  console_since $m >$EV/$1-console.txt; shot $EV/$1-screen.png; echo "!! $1: no new start within 10 minutes"; return 1; }
collect() { vssh 'sudo bash -s' <$CX >$EV/$1.txt 2>&1; }
early() { vssh 'B=$(tr -d - </proc/sys/kernel/random/boot_id); sudo cat /var/lib/lab-early/$B/a.txt; echo "########## b.txt"; sudo cat /var/lib/lab-early/$B/b.txt' >$EV/$1-early.txt 2>&1; }
word() { grep -o 'tgos-deployment:[a-z-]*:\?[a-z0-9-]*' "$1" | head -1; }
# starts_after MARK: the kernel starts and restarts on the console after MARK, one line each
starts_after() { console_since $1 | grep -anE "Linux version|reboot: Restarting system|Kernel panic|tgos-deployment:|emergency|Failed to execute|Freezing execution|BdsDxe: (loading|starting)" | cut -c1-200; }
