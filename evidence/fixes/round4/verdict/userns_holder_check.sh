#!/usr/bin/bash
# L4 / PM-2 on a real kernel (the WSL2 kernel of tgos-lab; no capability drop here, so every root process holds
# CAP_SYS_RAWIO): a process in a CHILD user namespace shows a full capability bounding set (set_cred_user_ns() gives a
# new namespace CAP_FULL_SET) but has no capability in the initial namespace (cap_capable() never grants an ancestor's),
# so collectors.rawio_holders() must not count it. An unprivileged user creates one with `unshare --user`.
set -uo pipefail
cd /srv/tgos-lab/repo
runuser -u nobody -- unshare --user --map-root-user sleep 60 &
sleep 1
child=$(pgrep -u nobody -n -x sleep)
echo "kernel $(uname -r); child user-namespace process: pid $child, user ns $(readlink /proc/$child/ns/user), init ns $(readlink /proc/1/ns/user)"
grep -E '^Cap(Bnd|Eff)' /proc/$child/status | tr '\n' ' '; echo
PYTHONPATH=src python3 - "$child" <<'PY'
import sys
from tgos.status import collectors
child = int(sys.argv[1])
holders, total, err = collectors.rawio_holders("/")
pids = {h["pid"] for h in holders}
print(f"rawio_holders('/'): error={err}, total={total} (every root process of this un-dropped WSL system), "
      f"child user-namespace pid {child} counted: {child in pids}; PID 1 counted: {1 in pids}")
flags = int(open("/proc/2/stat").read().rsplit(")", 1)[1].split()[6])
print(f"pid 2 here is '{open('/proc/2/comm').read().strip()}', PF_KTHREAD={bool(flags & 0x200000)}: WSL2 gives each distro "
      f"its own PID namespace without kernel threads, so pid 2 is a userspace root process and is counted "
      f"({2 in pids}); kernel-thread exclusion on a real kernel: live/live-fix4-verdict.txt step A")
PY
kill "$child" 2>/dev/null; wait 2>/dev/null
