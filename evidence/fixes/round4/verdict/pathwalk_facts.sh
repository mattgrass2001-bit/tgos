#!/usr/bin/bash
# IMG-3: kcmd.sysctl_path() mirrors the kernel's path walk for process_sysctl_arg(): the kernel opens "sys/<rest>"
# (every '.' -> '/') below its private proc mount with file_open_root_mnt() -> path lookup (fs/namei.c link_path_walk:
# repeated '/' are skipped; a trailing '/' requires a directory). The same lookup serves every open(2), so the WSL
# kernel's procfs shows the behaviour (any Linux kernel; this does not boot a TGOS kernel).
echo "kernel: $(uname -r)"
for p in /proc/sys/kernel/yama/ptrace_scope /proc/sys//kernel/yama/ptrace_scope /proc/sys///kernel//yama/ptrace_scope \
         /proc/sys/kernel/yama/ptrace_scope/ /proc/sys/kernel/yama/ /proc/sys/kernel; do
  if out=$(cat "$p" 2>&1); then echo "open($p): ok, value '$out'"; else echo "open($p): FAILS: ${out##*: }"; fi
done
python3 - <<'PY'
import os
for p in ("/proc/sys/kernel/yama", "/proc/sys/kernel"):
    try:
        os.open(p, os.O_WRONLY)
    except OSError as e:
        print(f"open({p}, O_WRONLY): {e.strerror} - a directory, as for a sysctl word with an empty rest")
PY
