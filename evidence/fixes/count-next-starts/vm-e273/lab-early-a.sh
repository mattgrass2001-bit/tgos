#!/usr/bin/bash
# Lab probe A (lab VM only; put in /etc by the lab, removed at the end): early in the real root, before greenboot's check. Records into
# /var/lib/lab-early/<boot id>/a.txt: the entry, kernel.panic, the panic note, grubenv, every process's capability sets (PID 1's
# first), plymouthd. Read-only apart from its own file.
O=/var/lib/lab-early/$(tr -d - </proc/sys/kernel/random/boot_id); mkdir -p $O
{ echo "# uptime $(cut -d' ' -f1 /proc/uptime)"
  echo "## entry: $(tr ' ' '\n' </proc/cmdline | grep -E '^(tgos\.mode|ostree|panic)=' | tr '\n' ' ')"
  echo "## kernel.panic: $(cat /proc/sys/kernel/panic)"
  echo "## /run/tgos-panic-restart: $(ls -lZ /run/tgos-panic-restart 2>&1) content '$(cat /run/tgos-panic-restart 2>/dev/null)'"
  echo "## grubenv"; grub2-editenv list 2>&1
  echo "## capability sets (pid comm CapInh CapPrm CapEff CapBnd CapAmb), every process"
  for s in /proc/[0-9]*/status; do awk '/^Name:/{n=$2} /^Pid:/{p=$2} /^CapInh:/{i=$2} /^CapPrm:/{r=$2} /^CapEff:/{e=$2} /^CapBnd:/{b=$2} /^CapAmb:/{a=$2} END{if (p) print p, n, i, r, e, b, a}' $s 2>/dev/null; done | sort -n
  echo "## /proc/sys/kernel/usermodehelper/bset: $(cat /proc/sys/kernel/usermodehelper/bset)"
  echo "## plymouthd: $(pgrep -a plymouthd || echo 'not running')"
} >$O/a.txt 2>&1
sync $O/a.txt $O
