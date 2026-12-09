#!/usr/bin/env bash
# Raw platform-security probe, run as root inside a guest: prints what the running system actually reports.
# (The product-quality collector lives in src/; this script is the lab's ground-truth cross-check.)
set -uo pipefail
sec() { printf '\n== %s ==\n' "$1"; }
command -v tpm2_pcrread >/dev/null || dnf -y -q install tpm2-tools mokutil keyutils >/dev/null 2>&1 || true

sec os;          grep -E '^(NAME|VERSION)=' /etc/os-release; uname -r
sec virt;        systemd-detect-virt || true
sec cmdline;     cat /proc/cmdline
sec secureboot;  mokutil --sb-state 2>&1
                 for v in SecureBoot SetupMode; do f=$(ls /sys/firmware/efi/efivars/$v-* 2>/dev/null | head -1); [[ -n "$f" ]] && echo "$v=$(od -An -t u1 -j4 -N1 "$f" | tr -d ' ')"; done
sec lockdown;    cat /sys/kernel/security/lockdown
sec lsm;         cat /sys/kernel/security/lsm; echo
sec modsig;      echo "sig_enforce param: $(cat /sys/module/module/parameters/sig_enforce 2>/dev/null || echo n/a)"
                 grep -E '^CONFIG_(MODULE_SIG|MODULE_SIG_FORCE|SECURITY_LOCKDOWN_LSM|LOCK_DOWN|BPF_LSM|LSM|KEXEC|KEXEC_SIG|KEXEC_FILE|INTEGRITY_MACHINE_KEYRING|RANDOMIZE_BASE|IMA|INTEL_IOMMU_DEFAULT_ON|IOMMU_DEFAULT)' "/boot/config-$(uname -r)" 2>/dev/null
sec keyrings;    for k in .builtin_trusted_keys .secondary_trusted_keys .platform .machine; do echo "-- $k"; keyctl show %:$k 2>/dev/null | tail -n +2 | sed 's/^/   /'; done
sec kexec;       sysctl kernel.kexec_load_disabled kernel.kexec_load_limit_panic kernel.kexec_load_limit_reboot 2>&1
sec tpm;         ls -l /dev/tpm* 2>&1; echo "major=$(cat /sys/class/tpm/tpm0/tpm_version_major 2>/dev/null)"; ls -l /sys/kernel/security/tpm0/ 2>&1
sec iommu;       ls /sys/class/iommu/ 2>&1
                 for g in /sys/kernel/iommu_groups/*; do printf '%s type=%s devs=%s\n' "${g##*/}" "$(cat "$g/type" 2>/dev/null)" "$(ls "$g/devices" | tr '\n' ' ')"; done | head -20
                 dmesg | grep -i -E 'DMAR|IOMMU|AMD-Vi|remapping' | head -15
sec hardening;   echo "randomize_va_space=$(cat /proc/sys/kernel/randomize_va_space)"; echo "kptr_restrict=$(cat /proc/sys/kernel/kptr_restrict)"
                 echo "ptrace_scope=$(cat /proc/sys/kernel/yama/ptrace_scope 2>/dev/null || echo n/a)"; echo "unprivileged_bpf_disabled=$(sysctl -n kernel.unprivileged_bpf_disabled)"
                 echo "perf_event_paranoid=$(cat /proc/sys/kernel/perf_event_paranoid)"; echo "selinux=$(getenforce 2>/dev/null)"
                 grep -o -w -E 'smep|smap|umip|user_shstk|ibt|pku|la57' /proc/cpuinfo | sort | uniq -c
sec pcrs;        tpm2_pcrread sha256:0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15 2>&1
sec eventlog;    if [[ -r /sys/kernel/security/tpm0/binary_bios_measurements ]]; then
                   tpm2_eventlog /sys/kernel/security/tpm0/binary_bios_measurements 2>/dev/null >/tmp/eventlog.yaml
                   echo "events by PCR/type:"; awk '/PCRIndex:/{p=$2} /EventType:/{print "  PCR " p " " $2}' /tmp/eventlog.yaml | sort | uniq -c
                   echo "PCR 8 strings (GRUB commands / kernel command line):"; grep -A0 'String:' /tmp/eventlog.yaml | grep -i -E 'kernel_cmdline|linux' | head -5
                 else echo "no event log exposed"; fi
