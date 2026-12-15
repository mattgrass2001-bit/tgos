#!/usr/bin/bash
# the six boots of KI-60, one after the other; each case's output in /srv/tgos-lab/work/ki60/caseN.txt
cd /work/tgos; R=/srv/tgos-lab/run/ki60.sh; O=/srv/tgos-lab/work/ki60
DS='systemctl is-active debug-shell.service; systemctl status debug-shell.service --no-pager 2>&1 | head -6; echo "tty9 processes: $(pgrep -a -t tty9 | tr "\n" ";")"'
SHOT="key ctrl-alt-f9 wait 4 shot $O/case1-tty9.png" bash $R 1 "p='\"' systemd.debug_shell=1 '\"'" "$DS" > $O/case1.txt 2>&1
bash $R 2 '-- vfio.enable_unsafe_noiommu_mode=1' 'modprobe vfio; echo "vfio noiommu: $(cat /sys/module/vfio/parameters/enable_unsafe_noiommu_mode 2>&1)"' > $O/case2.txt 2>&1
bash $R 3 'char-major-10-196.enable_unsafe_noiommu_mode=1' 'modprobe char-major-10-196; echo "rc $?"; echo "vfio noiommu: $(cat /sys/module/vfio/parameters/enable_unsafe_noiommu_mode 2>&1)"; lsmod | grep -E "^vfio" ; modprobe -c 2>/dev/null | grep -i "noiommu" | head -3' > $O/case3.txt 2>&1
bash $R 4 '-- init=/bin/sh' 'echo "PID 1: $(readlink /proc/1/exe) [$(tr "\0" " " </proc/1/cmdline)]"; systemctl status initrd-switch-root.service --no-pager 2>&1 | head -4; journalctl -b -o cat --no-pager 2>/dev/null | grep -iE "init=|/bin/sh|switch.root" | head -8' > $O/case4.txt 2>&1
bash $R 5 '-- -- rd.break' 'journalctl -b -o cat --no-pager 2>/dev/null | grep -iE "rd.break|breakpoint|dracut-pre-pivot|emergency" | head -8; systemctl list-units --no-pager --all "dracut*" 2>/dev/null | head -12' > $O/case5.txt 2>&1
SHOT="key ctrl-alt-f9 wait 4 shot $O/case6-tty9.png" bash $R 6 'x=\" systemd.debug_shell=1 y=\"' "$DS" > $O/case6.txt 2>&1
echo finished
