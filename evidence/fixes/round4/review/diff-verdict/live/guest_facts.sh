#!/usr/bin/bash
# Round 4 verdict live check (guest side, as root): the raw facts PM-2 judges, read independently of tgos (cross-check).
set -u
caps() { awk '/^Cap(Inh|Prm|Eff|Bnd|Amb):/ {printf "%s=%s ", $1, $2}' "/proc/$1/status"; }
echo "cmdline: $(cat /proc/cmdline)"
echo "boot_id: $(cat /proc/sys/kernel/random/boot_id)"
echo "PID 1: $(caps 1)"
echo "this root shell (sudo, started after boot): $(caps self)"
echo "usermodehelper/bset: $(cat /proc/sys/kernel/usermodehelper/bset | tr '\t' ' ')"
echo "processes in the initial user namespace with CAP_SYS_RAWIO (bit 17) in any set (kernel threads excluded):"
init=$(readlink /proc/1/ns/user)
for p in /proc/[0-9]*; do
  pid=${p##*/}; [[ -r $p/stat ]] || continue
  fl=$(sed 's/.*) //' $p/stat 2>/dev/null | awk '{print $7}'); [[ -n "$fl" ]] || continue
  (( fl & 0x200000 )) && continue
  [[ "$(readlink $p/ns/user 2>/dev/null)" == "$init" ]] || continue
  for s in CapInh CapPrm CapEff CapBnd CapAmb; do
    v=$(awk -v k="$s:" '$1==k {print $2}' $p/status 2>/dev/null); [[ -n "$v" ]] || continue
    if (( (16#$v >> 17) & 1 )); then echo "  $pid $(cat $p/comm 2>/dev/null) ($s)"; break; fi
  done
done
echo "processes in OTHER user namespaces holding bit 17 in CapBnd (must not count): $(for p in /proc/[0-9]*; do n=$(readlink $p/ns/user 2>/dev/null); [[ -n "$n" && "$n" != "$init" ]] || continue; v=$(awk '$1=="CapBnd:" {print $2}' $p/status 2>/dev/null); [[ -n "$v" ]] && (( (16#$v >> 17) & 1 )) && printf '%s:%s ' ${p##*/} $(cat $p/comm); done)"
for u in tgos-protected-hardening tgos-protected-sysctl; do
  echo "$u.service: is-enabled=$(systemctl is-enabled $u.service 2>&1) $(systemctl show -p LoadState -p ActiveState -p SubState -p Result -p UnitFileState $u.service | paste -sd ' ')"
done
echo "mask links: $(ls -l /etc/systemd/system/tgos-protected-*.service /run/systemd/generator.early/tgos-protected-*.service /run/systemd/system/tgos-protected-*.service 2>/dev/null | awk '{print $9,$10,$11}' | paste -sd ';')"
python3 - <<'PY'
import json, os
for f in ("/run/tgos/protected-hardening.json", "/run/tgos/protected-sysctl.json"):
    if not os.path.exists(f):
        print(f"{f}: ABSENT"); continue
    d = json.load(open(f))
    keep = {k: d.get(k) for k in ("schema", "result", "boot_id", "rawio_holders", "problems", "errors")}
    if "iommu_type_lock" in d:
        keep["lock_active"] = d["iommu_type_lock"].get("active")
    print(f"{f}: {json.dumps(keep)[:600]}")
PY
echo "sysctls now: ptrace_scope=$(cat /proc/sys/kernel/yama/ptrace_scope) kptr_restrict=$(cat /proc/sys/kernel/kptr_restrict) dmesg_restrict=$(cat /proc/sys/kernel/dmesg_restrict) unprivileged_bpf_disabled=$(cat /proc/sys/kernel/unprivileged_bpf_disabled) perf_event_paranoid=$(cat /proc/sys/kernel/perf_event_paranoid) kexec_load_disabled=$(cat /proc/sys/kernel/kexec_load_disabled) ldisc_autoload=$(cat /proc/sys/dev/tty/ldisc_autoload)"
# --- diff-verdict review additions
echo "lockdown: $(cat /sys/kernel/security/lockdown)"
echo "kexec_load_disabled file: $(ls -l /proc/sys/kernel/kexec_load_disabled 2>&1 | sed 's/.*kexec/kexec/')"
echo "dmesg (sysctl/initcall/kexec lines): $(dmesg 2>/dev/null | grep -E 'Failed to set sysctl|initcall .* blacklisted|blacklisting initcall' | sed 's/^\[[ 0-9.]*\] //' | paste -sd '|')"
echo "IOMMU group types: $(for g in /sys/kernel/iommu_groups/*; do printf '%s=%s ' ${g##*/} $(cat $g/type 2>/dev/null); done)"
echo "selftest: $(cat /run/tgos/protected-selftest.txt 2>/dev/null | paste -sd ' ')"
