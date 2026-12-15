#!/usr/bin/env bash
# Restarts the running VM COUNT times as it is. CPU: processor time that the VM gets (100% = one core for its four), IOPS: how many reads and how many writes of the
# disk per second; "none": no limit. One line per start. COLD=1 in the environment: the VM's disk files leave the PC's cache before every start.
# EARLY=SECONDS: the limits hold only for so long after each restart.
# The VM must run in a scope of its own for the limits: systemd-run --scope --unit=status-vm lab/vm-start.sh status-boot --sb on
# A start that is not up after 15 minutes: picture, the guest's memory in a file, and the VM stays as it is. usage: restarts.sh COUNT CPU IOPS OUTFILE
source /work/tgos/lab/lib.sh
set +e
S=/srv/tgos-lab/work/status
G="$REPO/lab/vm-ssh.sh status-boot"
[[ $2 == none ]] && q="" || q=$2
[[ $3 == none ]] && n=infinity || n=$3
OUT=$4
limit() { systemctl set-property --runtime status-vm.scope CPUQuota="$1" IOReadIOPSMax="$LAB_ROOT $2" IOWriteIOPSMax="$LAB_ROOT $2"; }
limit "$q" "$n"
echo "# $(date -u +%FT%TZ) VIRTUAL. $1 starts, processor time: $2, disk operations per second: $3${COLD:+, its disk files not cached}${EARLY:+, limits for the first $EARLY s}, load $(cut -d' ' -f1-3 /proc/loadavg) (io.max: $(cat /sys/fs/cgroup/system.slice/status-vm.scope/io.max))" >>"$OUT"
old=$($G cat /proc/sys/kernel/random/boot_id)
for i in $(seq "$1"); do
  limit "$q" "$n"
  [[ -z ${COLD:-} ]] || for f in "$(vm_dir status-boot)/disk.qcow2" "$S/base.qcow2"; do [[ ! -e $f ]] || dd of="$f" oflag=nocache conv=notrunc,fdatasync count=0 status=none; done
  $G 'sudo systemctl reboot' >/dev/null 2>&1
  t0=$SECONDS; new=
  while (( SECONDS - t0 < 900 )); do
    sleep 2
    (( SECONDS - t0 < ${EARLY:-9999} )) || limit "" infinity
    new=$(timeout 60 $G cat /proc/sys/kernel/random/boot_id 2>/dev/null)
    [[ "$new" =~ ^[0-9a-f-]{36}$ && "$new" != "$old" ]] && break
    new=
  done
  if [[ -z $new ]]; then
    echo "$i NOT UP after 15 minutes, $(date -u +%FT%TZ), load $(cut -d' ' -f1-3 /proc/loadavg)" >>"$OUT"
    python3 "$REPO/lab/vm-display.py" status-boot shot "$S/hang.png" >/dev/null
    python3 -I - "$(vm_dir status-boot)/run/qmp.sock" "$S/hang.mem" <<'P' >>"$OUT" 2>&1
import json, socket, sys
s = socket.socket(socket.AF_UNIX); s.connect(sys.argv[1]); f = s.makefile("rw")
f.readline()
def cmd(name, **a):
    f.write(json.dumps({"execute": name, "arguments": a}) + "\n"); f.flush()
    while True:
        r = json.loads(f.readline())
        if "return" in r or "error" in r: return r
cmd("qmp_capabilities")
print("memory:", cmd("dump-guest-memory", paging=False, protocol="file:" + sys.argv[2]))
P
    exit 1
  fi
  old=$new
  timeout 700 $G 'timeout 600 systemctl is-system-running --wait >/dev/null 2>&1; sudo python3 -I -' >>"$OUT" 2>&1 <<P
import json, re, subprocess
run = lambda *c: subprocess.run(c, capture_output=True, text=True).stdout
j = run("journalctl", "-b", "-o", "short-monotonic", "--no-hostname", "--no-pager", "-u", "plymouth-quit-wait", "-u", "tgos-status", "-u", "tgos-protected-hardening")
at = lambda what: float(re.search(r"^\[ *([0-9.]+)\] systemd\[1\]: " + what, j, re.M)[1])
ended = int(re.search(r"=(\d+)", run("systemctl", "show", "plymouth-start", "-p", "ExecMainExitTimestampMonotonic"))[1]) / 1e6
w = re.search(r"\]: (waited .*)", j)
d = json.load(open("/run/tgos/status.json"))
print(f"$i drop {at('Finished tgos-protected-hard'):8.3f} | unit over {at('Finished plymouth-quit-wait'):8.3f} | check began {at('Starting tgos-status'):8.3f} | plymouthd gone {ended:8.3f} | {d['verdict']['state']} | {w[1] if w else 'no wait'}")
P
done
echo "# $(date -u +%FT%TZ) end, load $(cut -d' ' -f1-3 /proc/loadavg)" >>"$OUT"
