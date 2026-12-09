#!/usr/bin/bash
# Round 4 (verdict engineer): which systemd / dracut kernel-command-line words the BUILT TGOS 0.1.1 image honours, so
# that K-6's unit-control/debug list (IMG-1) and PM-2's unit checks rest on the shipped versions, not on memory.
# Read-only: `podman run --rm --pull=never --network=none` on the existing images, nothing written to them.
# Run inside tgos-lab:  bash evidence/fixes/round4/verdict/systemd_dracut_facts.sh > evidence/fixes/round4/verdict/systemd_dracut_facts.txt
set -uo pipefail
for IMG in localhost/tgos:dev2 localhost/tgos-nvidia:dev; do
echo "################ image $IMG ($(podman image inspect --format '{{.Id}}' "$IMG" | cut -c1-12))"
timeout 300 podman run --rm -i --pull=never --network=none "$IMG" bash -s <<'EOS'
set -uo pipefail
man1() { zcat "/usr/share/man/$1" 2>/dev/null | sed -e 's/\\&//g' -e 's/\\fI//g' -e 's/\\fB//g' -e 's/\\fR//g' -e 's/\\-/-/g'; }
echo "--- versions"; rpm -q systemd dracut kernel ostree 2>/dev/null
echo "--- kernel-command-line(7): systemd PID 1, debug-generator, run-generator and SysV compatibility words"
man1 man7/kernel-command-line.7.gz | grep -E '^(systemd\.unit=|systemd\.mask=|systemd\.break=|systemd\.run=|-b, |systemd\.restrict_filesystem_access=|systemd\.sysext=|modules_load=)'
echo "--- systemd(1): what the SysV words and the rd. prefix do"
man1 man1/systemd.1.gz | grep -n -E -A3 '^(systemd\.unit=|-b$|emergency|rescue|single|rd\.systemd\.unit)' | head -40
man1 man1/systemd.1.gz | grep -n -i -E 'prefixed with "?rd\.|rd\. prefix|initrd.*rd\.' | head -10
echo "--- systemd(1): confirm_spawn / setenv / set_credential / crash_* / service_watchdogs / credentials_boot_policy"
man1 man1/systemd.1.gz | grep -n -A4 -E '^systemd\.(confirm_spawn|setenv=|set_credential=|crash_shell|crash_action=|service_watchdogs|credentials_boot_policy=|import_credentials=)' | head -80
echo "--- systemd-debug-generator(8)"
man1 man8/systemd-debug-generator.8.gz | grep -v '^\.' | head -60
echo "--- systemd-fstab-generator(8): mount-extra / swap-extra / mount.usr"
man1 man8/systemd-fstab-generator.8.gz | grep -n -A3 -E '^(systemd\.mount-extra=|systemd\.swap-extra=|mount\.usr=)' | head -30
echo "--- systemd-system.conf(5): RestrictFileSystemAccess="
man1 man5/systemd-system.conf.5.gz | grep -n -A8 -E '^RestrictFileSystemAccess=' | head -20
echo "--- systemd.system-credentials(7): credentials that create units/drop-ins or sysctls"
man1 man7/systemd.system-credentials.7.gz | grep -n -A2 -E '^(systemd\.extra-unit\.|systemd\.unit-dropin\.|sysctl\.extra|tmpfiles\.extra)' | head -30
echo "--- binary strings (option names compiled into the shipped binaries; count of exact lines)"
core=$(ls /usr/lib64/systemd/libsystemd-core-*.so); shared=$(ls /usr/lib64/systemd/libsystemd-shared-*.so)
for w in systemd.unit systemd.setenv systemd.confirm_spawn systemd.service_watchdogs systemd.crash_shell systemd.crash_chvt \
         systemd.crash_reboot systemd.crash_action systemd.set_credential systemd.set_credential_binary \
         systemd.import_credentials systemd.credentials_boot_policy systemd.dump_core systemd.restrict_filesystem_access; do
  printf '%-38s systemd=%s core=%s\n' "$w" "$(strings -n 6 /usr/lib/systemd/systemd | grep -c -x -F "$w")" "$(strings -n 6 "$core" | grep -c -x -F "$w")"
done
G=/usr/lib/systemd/system-generators
for w in systemd.mask systemd.wants systemd.debug_shell systemd.default_debug_tty systemd.break \
         systemd.extra-unit. systemd.unit-dropin. ; do
  printf '%-38s debug-generator=%s\n' "$w" "$(strings -n 6 $G/systemd-debug-generator "$shared" | grep -c -F "$w")"
done
for w in systemd.run systemd.run_success_action systemd.run_failure_action; do
  printf '%-38s run-generator=%s\n' "$w" "$(strings -n 6 $G/systemd-run-generator | grep -c -x -F "$w")"
done
for w in systemd.mount-extra systemd.swap-extra mount.usr mount.usrfstype mount.usrflags; do
  printf '%-38s fstab-generator=%s\n' "$w" "$(strings -n 6 $G/systemd-fstab-generator | grep -c -F "$w")"
done
echo "SysV words table in the shared library (runlevel_to_target):"; strings -n 1 "$shared" | grep -n -x -E 'emergency|rescue|single|-b|-s' | head
echo "SystemdOptions EFI variable strings:"; strings -n 6 "$shared" | grep -i -E 'SystemdOptions|SYSTEMD_EFI_OPTIONS' | head
echo "--- coreos-sulogin-force-generator (which words give a password-less root shell on a locked root account)"
grep -n -E 'have_some_karg ' $G/coreos-sulogin-force-generator
echo "--- dracut.cmdline(7): debug / shell / interactive words"
man1 man7/dracut.cmdline.7.gz | grep -n -A3 -E '^(rd\.break|rd\.shell|rd\.cmdline=ask|rd\.emergency=|rd\.debug|init=|rdinit=)' | head -60
echo "--- dracut getargbool (which values are false)"
lib=$(ls /usr/lib/dracut/modules.d/*/dracut-lib.sh | head -1); echo "$lib"
awk '/^getargbool\(\)/,/^}/' "$lib"
echo "--- dracut: units/scripts that honour rd.cmdline=ask and rd.shell"
grep -rl -E 'rd\.cmdline|cmdline=ask' /usr/lib/dracut/modules.d 2>/dev/null | head
grep -rn -E 'getargbool [0-9] rd\.shell' /usr/lib/dracut/modules.d 2>/dev/null | head
EOS
done
