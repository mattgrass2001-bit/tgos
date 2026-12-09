#!/usr/bin/bash
# Skeptic live check (guest side, run as root): the facts IMG-1/2/3 are about, read from the running guest.
set -u
cap17() { local b; b=$(awk '/^CapBnd:/ {print $2}' "/proc/$1/status"); if (( (16#$b >> 17) & 1 )); then echo "CapBnd $b (CAP_SYS_RAWIO PRESENT)"; else echo "CapBnd $b (no CAP_SYS_RAWIO)"; fi; }
echo "cmdline: $(cat /proc/cmdline)"
echo "lockdown: $(cat /sys/kernel/security/lockdown)"
echo "PID 1: $(cap17 1)"
echo "this root shell (sudo, started after boot): $(cap17 self)"
b=$(cut -f1 /proc/sys/kernel/usermodehelper/bset); echo "usermodehelper/bset low word $b: CAP_SYS_RAWIO bit=$(( (b >> 17) & 1 ))"
for u in tgos-protected-hardening tgos-protected-sysctl tgos-protected-selftest; do
  echo "$u.service: is-enabled=$(systemctl is-enabled $u.service 2>&1) $(systemctl show -p LoadState -p ActiveState -p Result -p ExecMainStartTimestampMonotonic $u.service | paste -sd ' ')"
done
echo "generator.early tgos links: $(find /run/systemd/generator.early -name 'tgos*' -printf '%f -> %l ' 2>/dev/null)"
echo "/etc mask link: $(readlink /etc/systemd/system/tgos-protected-hardening.service 2>/dev/null || echo none)"
echo "/run/tgos: $(ls /run/tgos 2>/dev/null | paste -sd ' ')"
python3 - <<'PY'
import json, os
for f in ("/run/tgos/protected-hardening.json", "/run/tgos/protected-sysctl.json"):
    if not os.path.exists(f):
        print(f"{f}: ABSENT")
        continue
    d = json.load(open(f))
    if "iommu_type_lock" in d:
        l = d["iommu_type_lock"]
        print(f"{f}: result={d['result']} time={d['time']} lock.active={l['active']} pid1_capbnd_after={l['pid1_capbnd_after']} "
              f"selftest={l['self_test']['iommu_type_write']} problems={d['problems']}")
    else:
        print(f"{f}: result={d['result']} time={d['time']} errors={len(d['errors'])} applied: "
              + "; ".join(f"{i['sysctl']} {i.get('before')}->{i.get('after')}" for i in d["applied"]))
PY
echo "sysctls now: kernel.yama.ptrace_scope=$(cat /proc/sys/kernel/yama/ptrace_scope) kernel.dmesg_restrict=$(cat /proc/sys/kernel/dmesg_restrict) dev.tty.ldisc_autoload=$(cat /proc/sys/dev/tty/ldisc_autoload) kernel.sysrq=$(cat /proc/sys/kernel/sysrq)"
echo "/sys/kernel/mm/transparent_hugepage/khugepaged/defrag=$(cat /sys/kernel/mm/transparent_hugepage/khugepaged/defrag)"
echo "iommu groups: $(ls /sys/kernel/iommu_groups | wc -l), types: $(cat /sys/kernel/iommu_groups/*/type | sort | uniq -c | tr -s ' \n' ' ')"
journalctl -k -b --no-pager -o cat | grep -E "sysctl parameter" | head -3 | sed 's/^/kernel log: /'
journalctl -b --no-pager -o cat -u tgos-protected-sysctl.service | grep -v '^$' | tail -2 | sed 's/^/journal tgos-protected-sysctl: /'
journalctl -b --no-pager -o cat -u tgos-protected-hardening.service | grep -v '^$' | tail -1 | cut -c1-220 | sed 's/^/journal tgos-protected-hardening: /'
