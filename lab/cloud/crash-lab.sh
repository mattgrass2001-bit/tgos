#!/usr/bin/env bash
# Crash the image's kernel in QEMU without KVM, in about 30 s per start, with its systemd, the crash report's own programs and units, and UEFI firmware
# whose variables outlive the crash (E-520). Not the image: a small system in one initramfs with the base's files, without SELinux, without greenboot
# (a one-second stand-in passes its check) and without a desktop. The whole image is tried by lab/edge-cases.py.
#
#   lab/cloud/crash-lab.sh BASE WORK CASE      BASE = the unpacked base image (tools/unpack-base.py); needs qemu-system-x86, ovmf, btrfs-progs, busybox-static
#
# CASE   loop      a panic 5 s after each healthy start, until the PC no longer restarts by itself; then a normal restart; then power off
#        shutdown  a panic while an ordinary service stops at the shutdown; then a start by hand
#        full      a panic, then /var has room for a small note and not for a report at the next start, then there is room again
#        busy      no panic: the PC is switched off while more than 100 MB of a download still wait for a disk that writes 5 MB/s; then an ordinary start
#        hang      no panic: the collector notes the start and then never ends (a line put into it for this case); the PC is switched off as usual; then an ordinary start
#        soft      a panic; in the next start an error that the kernel survives (its own test module), then `systemctl soft-reboot`, which starts the system
#                  again without the kernel; then an ordinary start
#        off       no panic: the PC resets by itself, and the next start reads in the journal when it ran last and why it went off (D-389). In a virtual machine this kernel does not say why
#                  (print_s5_reset_status_mmio in arch/x86/kernel/cpu/amd.c ends there), so the words stand on its command line, and the program looks for them in the kernel's line about that
#        keys      no panic: the left Ctrl, the left Alt and Delete (D-290), pressed on the machine's keyboard for two seconds, for seven, with a fourth key, a second time
#                  while the shutdown hangs, after the unit has run twice, after a second write of the same keys, which the unit never makes, after Ctrl+Alt+PrtSc, and where the console reads the keyboard
# Each start prints lines that begin with LAB to WORK/CASE.log. The last lines say what the case had to show; the exit code is 1 if it did not. The small
# system is made anew each time, from this checkout.
set -euo pipefail
base=$(realpath "$1") work=$2 case=$3
repo=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
mkdir -p "$work"; cd "$work"
kernel=$(basename "$(echo "$base"/usr/lib/modules/*)")
r=$PWD/root
rm -rf "$r"; mkdir -p "$r"/{dev,etc/systemd,proc,root,run,sys,tmp,var,usr/{bin,lib64,libexec/tgos,lib/{systemd/system,sysctl.d}}}
ln -s usr/bin "$r/bin"; ln -s usr/bin "$r/sbin"; ln -s usr/lib "$r/lib"; ln -s usr/lib64 "$r/lib64"; ln -s usr/lib/systemd/systemd "$r/init"
take() {  # a program of the base and the libraries it names
  local f=$1 l; install -D "$base/$f" "$r/$f"
  for l in $(chroot "$base" /usr/bin/bash -c "LD_TRACE_LOADED_OBJECTS=1 /usr/lib64/ld-linux-x86-64.so.2 '/$f'" 2>/dev/null | grep -oE '/[^ ]+\.so[^ ]*'); do
    [[ -e $r/usr/lib64/$(basename "$l") ]] || cp -L "$base/$l" "$r/usr/lib64/"; done; }
for f in bash cat chmod cp date dd df echo find grep head id journalctl ls mkdir mount mv od rm sleep stat sync systemctl true umount; do take usr/bin/$f; done
take usr/bin/insmod; cp "$base/usr/lib/modules/$kernel/kernel/lib/test_lockup.ko" "$r/usr/lib/"
for f in systemd systemd-executor systemd-journald systemd-pstore systemd-shutdown systemd-sysctl; do take usr/lib/systemd/$f; done
cp -L "$base"/usr/lib64/ld-linux-x86-64.so.2 "$r/usr/lib64/"; ln -sf bash "$r/usr/bin/sh"
py=$(cd "$base/usr/bin" && ls python3.* | grep -xE 'python3\.[0-9]+' | head -1); take usr/bin/$py; ln -sf "$py" "$r/usr/bin/python3"
mkdir -p "$r/usr/lib64/$py"; (cd "$base/usr/lib64/$py" && find . -name __pycache__ -prune -o \( -name test -o -name idlelib -o -name ensurepip -o -name site-packages \) -prune -o -type f -print0 | cpio -0pdm --quiet "$r/usr/lib64/$py")
for l in "$r/usr/lib64/$py"/lib-dynload/*.so; do :; done
cp -L "$base"/usr/lib64/{libz.so.1,libcrypto.so.*,libexpat.so.1,libseccomp.so.2} "$r/usr/lib64/" 2>/dev/null || true
for u in basic.target emergency.target final.target local-fs-pre.target local-fs.target modprobe@.service multi-user.target paths.target poweroff.target reboot.target rescue.target \
         shutdown.target slices.target sockets.target swap.target sysinit.target timers.target umount.target systemd-journald{.service,.socket,-dev-log.socket} systemd-poweroff.service \
         systemd-reboot.service systemd-pstore.service; do cp "$base/usr/lib/systemd/system/$u" "$r/usr/lib/systemd/system/"; done
ln -s multi-user.target "$r/usr/lib/systemd/system/default.target"
install -D -m 0644 "$base/usr/lib/modules/$kernel/modules.dep" "$r/usr/lib/modules/$kernel/modules.dep"
printf 'NAME="TGOS"\nTGOS_VERSION="0.1.99"\n' >"$r/etc/os-release"; echo 0123456789abcdef0123456789abcdef >"$r/etc/machine-id"; echo annas-pc >"$r/etc/hostname"
printf 'root:x:0:0::/root:/usr/bin/bash\nanna:x:1000:1000:Anna:/home/anna:/usr/bin/bash\n' >"$r/etc/passwd"; printf 'root:x:0:\nwheel:x:10:anna\nanna:x:1000:\n' >"$r/etc/group"

# TGOS's own files, as they are in this checkout
install -m 0755 "$repo"/image/files/usr/libexec/tgos/{tgos-crash-report,tgos-panic-restart-end} "$r/usr/libexec/tgos/"
install -m 0644 "$repo"/image/files/usr/lib/systemd/system/{tgos-crash-report,tgos-crash-shutdown,tgos-panic-restart-end}.service "$r/usr/lib/systemd/system/"
install -m 0755 "$repo/image/files/usr/lib/dracut/modules.d/99tgos-pin/tgos-panic-restart.sh" "$r/usr/libexec/tgos-panic-restart"
sys=$r/usr/lib/systemd/system
if [[ $case == keys ]]; then
  ln -s systemctl "$r/usr/bin/reboot"                       # what the kernel starts, as /sbin/reboot
  install -m 0644 "$repo/image/files/usr/lib/systemd/system/tgos-restart-keys.service" "$base/usr/lib/systemd/system/systemd-sysctl.service" "$sys/"
  grep -x 'kernel.sysrq = 16' "$base/usr/lib/sysctl.d/50-default.conf" >"$r/usr/lib/sysctl.d/50-default.conf"
  mkdir -p "$sys/sysinit.target.wants"; ln -s ../tgos-restart-keys.service ../systemd-sysctl.service "$sys/sysinit.target.wants/"
fi
unit() { printf '%b' "$2" >"$sys/$1"; }
unit tgos-panic-restart.service '[Unit]\nDefaultDependencies=no\nBefore=sysinit.target\n[Service]\nType=oneshot\nRemainAfterExit=yes\nExecStart=/usr/libexec/tgos-panic-restart\n'
# Not a mount unit: it would wait for udev, which is not here.
unit lab-var.service '[Unit]\nDefaultDependencies=no\nConflicts=shutdown.target\nBefore=local-fs.target tgos-crash-report.service systemd-pstore.service\n[Service]\nType=oneshot\nRemainAfterExit=yes\nExecStart=/usr/bin/mount -t btrfs /dev/vda /var\n'
unit greenboot-healthcheck.service '[Unit]\nBefore=greenboot-success.target\n[Service]\nType=oneshot\nRemainAfterExit=yes\nExecStart=/usr/bin/sleep 1\n'
unit greenboot-success.target '[Unit]\nRequires=greenboot-healthcheck.service\nAfter=greenboot-healthcheck.service\n'
unit lab.service '[Unit]\nAfter=tgos-panic-restart-end.service greenboot-success.target\n[Service]\nExecStart=/usr/bin/lab\nStandardOutput=tty\nStandardError=tty\nTTYPath=/dev/ttyS0\n'
# An ordinary service, which stops while a shutdown goes on, after the restart was switched off
unit lab-late.service '[Unit]\nBefore=tgos-panic-restart-end.service\n[Service]\nType=oneshot\nRemainAfterExit=yes\nExecStart=/usr/bin/true\nExecStop=/usr/bin/lab late\nStandardOutput=tty\nTTYPath=/dev/ttyS0\n'
flood='an uncorrected error caused a data fabric sync flood event'
if [[ $case == off ]]; then       # with a journal that outlives the start, as in the image
  cp "$base/usr/lib/systemd/system/systemd-journal-flush.service" "$sys/"
  sed -i 's|^ExecStart=.*|&\nExecStartPost=/usr/bin/mkdir -p /var/log/journal|' "$sys/lab-var.service"
  sed -i "s|^NOTED = .*|NOTED = \"Command line: \"|; s|\"$flood\"|\"$flood initrd=initrd\"|" "$r/usr/libexec/tgos/tgos-crash-report"
  [[ $(grep -cE '^NOTED = "Command line: "$|initrd=initrd": "machine_check"' "$r/usr/libexec/tgos/tgos-crash-report") == 2 ]] || { echo "the program has no such lines any more" >&2; exit 2; }
fi
if [[ $case == hang ]]; then      # just before its answer
  sed -i 's|^    answer(why or "yes")$|    __import__("subprocess").run(["/usr/bin/lab", "hang"])\n&|' "$r/usr/libexec/tgos/tgos-crash-report"
  [[ $(grep -c '"/usr/bin/lab", "hang"' "$r/usr/libexec/tgos/tgos-crash-report") == 1 ]] || { echo "the program has no such line any more" >&2; exit 2; }
fi
for u in tgos-crash-report tgos-crash-shutdown tgos-panic-restart-end; do mkdir -p "$sys/$u.service.d"; printf '[Service]\nStandardOutput=tty\nStandardError=tty\nTTYPath=/dev/ttyS0\n' >"$sys/$u.service.d/lab.conf"; done
for t in sysinit.target:systemd-journald.service sysinit.target:systemd-pstore.service sysinit.target:tgos-crash-report.service sysinit.target:tgos-crash-shutdown.service sysinit.target:tgos-panic-restart.service multi-user.target:lab-late.service \
         local-fs.target:lab-var.service greenboot-success.target:tgos-panic-restart-end.service multi-user.target:greenboot-success.target multi-user.target:lab.service; do
  mkdir -p "$sys/${t%%:*}.wants"; ln -sf "../${t#*:}" "$sys/${t%%:*}.wants/"; done
if [[ $case == off ]]; then
  ln -s ../systemd-journal-flush.service "$sys/sysinit.target.wants/"
  printf 'ExecStartPre=/usr/bin/grep -E "^(CapBnd|NoNewPrivs|Seccomp):" /proc/self/status\n' >>"$sys/tgos-crash-report.service.d/lab.conf"
fi
cat >"$r/usr/bin/lab" <<'LAB'
#!/usr/bin/bash
# What this start does. /dev/vdb's first byte counts the starts.
name=$(grep -oE 'lab=[a-z]+' /proc/cmdline); name=${name#lab=}
say() { echo "LAB $(cut -d' ' -f1 /proc/uptime 2>/dev/null || head -c 6 /proc/uptime) $*"; }
n=$(od -An -tu1 -N1 /dev/vdb); n=$((n))
crash() { say "start $n: panic"; echo 1 >/proc/sys/kernel/sysrq; echo c >/proc/sysrq-trigger; }
if [[ ${1:-} == hang ]]; then
  [[ $n == 0 ]] && { say "start 1: the collector hangs"; sleep infinity; }
  exit 0
fi
if [[ ${1:-} == late ]]; then
  sleep 5                                                   # the emulated processor needs 2 s for the note
  [[ $name == busy ]] && sleep 5                            # and waits 5 s for a busy disk
  [[ $name == keys && $n == 2 ]] && { say "start 2: the shutdown hangs"; say "keys 1000 ctrl-alt-delete"; sleep 80; say "start 2: nothing ended it"; }
  say "start $n: shutdown, kernel.panic=$(cat /proc/sys/kernel/panic) store=$(cat /sys/module/pstore/parameters/backend) $(cat /var/lib/tgos/crash/session.json) $(cd /var/lib/tgos/crash; echo stopping-*)"
  [[ $name == shutdown && $n == 1 ]] && crash
  exit 0
fi
n=$((n + 1)); printf "\\x$(printf %02x $n)" | dd of=/dev/vdb conv=notrunc bs=1 count=1 status=none; sync /dev/vdb
for u in tgos-crash-report tgos-crash-shutdown systemd-pstore tgos-panic-restart-end; do say "start $n: $u $(systemctl show -P Result -P ActiveState -P ExecMainStatus $u.service | head -c 60 | while read -r x; do echo -n "$x "; done)"; done
say "start $n: allow='$(cat /run/tgos-crash/allow)' kernel.panic=$(cat /proc/sys/kernel/panic) store=$(cat /sys/module/pstore/parameters/backend) kmsg_bytes=$(cat /sys/module/pstore/parameters/kmsg_bytes) room=$(stat -f -c '%a*%S' /sys/firmware/efi/efivars)"
ls -la /var/lib/tgos /var/lib/tgos/crash /var/lib/tgos/problems /run/tgos-crash | while read -r x; do say "  $x"; done
cat /var/lib/tgos/crash/session.json; echo
for f in /var/lib/tgos/problems/*.json; do [[ -e $f ]] && { say "== $f"; cat "$f"; echo; }; done
[[ $n == 2 ]] && for f in /var/lib/tgos/problems/*.txt; do [[ -e $f ]] && { say "== $f"; cat "$f"; }; done
sleep 3
console_off() { python3 -c 'import fcntl; fcntl.ioctl(open("/dev/tty0"), 0x4B45, 4)' || say "the console still reads the keyboard"; }      # K_OFF, as on a desktop: the console does not see the keys
hold() { say "keys 7000 ctrl-alt-delete"; sleep 4; say "start $n: still running after four seconds"; sleep 26; say "start $n: the keys did nothing"; systemctl reboot; }
case $name:$n in
  loop:[123]) crash ;;
  loop:4) say "start 4: a normal restart"; systemctl reboot ;;
  shutdown:1) systemctl poweroff ;;
  soft:1) crash ;;
  soft:2) at=$(grep ' linux_banner$' /proc/kallsyms); say "start 2: an error of the kernel"; insmod /usr/lib/test_lockup.ko time_secs=0 lock_spinlock_ptr=0x${at%% *}
          sleep 3; say "start 2: still running; a restart without the kernel"; systemctl soft-reboot ;;
  soft:3) say "start 3: a normal restart"; systemctl reboot ;;
  full:1) dd if=/dev/urandom of=/var/8k bs=4k count=2 status=none; sync; dd if=/dev/urandom of=/var/fill bs=1M status=none; dd if=/dev/urandom of=/var/fill2 bs=4k status=none; rm /var/8k; sync; df /var | while read -r x; do say "start 1: $x"; done; crash ;;
  full:2) rm -f /var/fill /var/fill2; sync; systemctl reboot ;;
  off:1) journalctl --sync; say "start 1: goes off"; echo 1 >/proc/sys/kernel/sysrq; echo b >/proc/sysrq-trigger ;;
  off:2) systemctl show -P ExecMainStartTimestampMonotonic -P ExecMainExitTimestampMonotonic tgos-crash-report.service | { read -r a; read -r b; say "start 2: the program took $(((b - a) / 1000)) ms"; }
         say "start 2: power off"; systemctl poweroff ;;
  busy:1) dd if=/dev/zero of=/var/download bs=1M count=300 status=none; say "start 1: $(grep Dirty /proc/meminfo)"; systemctl poweroff ;;
  keys:1) console_off; say "start 1: $(cd /sys/module/sysrq/parameters; echo "$(cat reset_seq)" "$(cat sysrq_downtime_ms)" "$(cat /proc/sys/kernel/sysrq)")"
          say "keys 2000 ctrl-alt-delete"; sleep 9; say "start 1: still running after two seconds"
          say "keys 7000 ctrl-alt-delete-a"; sleep 10; say "start 1: still running after a fourth key"
          say "keys 7000 ctrl_r-alt-delete"; sleep 10; say "start 1: still running after the right Ctrl key"; hold ;;
  keys:2) console_off; hold ;;
  keys:3) console_off; systemctl restart tgos-restart-keys.service; say "start 3: the unit ran again: $(cat /sys/module/sysrq/parameters/reset_seq)"; hold ;;
  keys:4) console_off; say "keys 200 a"; sleep 3; echo 29,56,111 >/sys/module/sysrq/parameters/reset_seq; hold ;;      # a second write, after a key was pressed
  keys:5) console_off; say "keys 100 ctrl-alt-print"; sleep 2; say "keys 7000 ctrl-alt"; sleep 30; say "start 5: Ctrl and Alt did nothing"; systemctl reboot ;;      # a screen shot, with Ctrl let go first
  keys:6) console_off; say "keys 100 ctrl-alt-print"; sleep 2; say "keys 200 a"; sleep 2; hold ;;                                                                  # ... and then another key
  keys:7) hold ;;                                           # the console reads the keyboard, as at a text login: systemd gets Ctrl+Alt+Del and starts an ordinary restart (this keyboard repeats nothing, E-738)
  *) say "start $n: power off"; systemctl poweroff ;;
esac
LAB
sed -i 's/cut -d. . -f1 \/proc\/uptime 2>\/dev\/null || //' "$r/usr/bin/lab"; chmod 755 "$r/usr/bin/lab"
(cd "$r" && find . -print0 | cpio -0o -H newc --quiet) | gzip -1 >ird.gz
cp /usr/share/OVMF/OVMF_VARS_4M.fd "$case.vars"; rm -f "$case.disk" "$case.log"
size=300M speed=; [[ $case != busy ]] || { size=3G speed=,throttling.bps-write=5000000; }
truncate -s $size "$case.disk"; mkfs.btrfs -q -f "$case.disk"; truncate -s 1M "$case.count"; printf '\0' | dd of="$case.count" conv=notrunc bs=1 status=none
press() {  # what a start asks for with "LAB <time> keys MILLISECONDS KEYS" is pressed on the machine's keyboard, all at once, and let go after that time
  exec python3 -I - "$PWD/$case.part" "$PWD/$case.qmp" <<'PRESS'
import json, re, socket, sys, time
done = 0
while True:
    time.sleep(0.2)
    try:
        asked = re.findall(rb"LAB [0-9.]+ +keys ([0-9]+) ([a-z_-]+)\r?\n", open(sys.argv[1], "rb").read())
    except OSError:
        continue
    for ms, keys in asked[done:]:
        done += 1
        with socket.socket(socket.AF_UNIX) as s, s.makefile("rw") as f:
            s.connect(sys.argv[2]); f.readline()
            for command in ({"execute": "qmp_capabilities"}, True, False):
                if isinstance(command, bool):
                    if not command:
                        time.sleep(int(ms) / 1000)
                    command = {"execute": "input-send-event", "arguments": {"events": [
                        {"type": "key", "data": {"down": command, "key": {"type": "qcode", "data": k}}} for k in keys.decode().split("-")]}}
                f.write(json.dumps(command) + "\n"); f.flush()
                while '"event"' in (answer := f.readline()):
                    pass
                assert '"return"' in answer, answer
PRESS
}
run() {  # SECONDS: until the machine switches itself off, or is taken for stopped
  local rc monitor=() words=
  [[ $case != off ]] || words=" x86/amd: Previous system reset reason [0x08000800]: $flood"
  if [[ $case == keys ]]; then monitor=(-qmp "unix:$PWD/$case.qmp,server=on,wait=off"); press & fi
  timeout "$1" qemu-system-x86_64 -machine q35 -accel tcg -cpu max -m 1900 -nographic -nodefaults -serial "file:$case.part" -drive if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd \
    -drive if=pflash,format=raw,file="$case.vars" -drive if=virtio,format=raw,file="$case.disk"$speed -drive if=virtio,format=raw,file="$case.count" -kernel "$base/usr/lib/modules/$kernel/vmlinuz" \
    "${monitor[@]}" -initrd ird.gz -append "console=ttyS0 loglevel=4 selinux=0 systemd.show_status=0 lab=$case$words" && rc=0 || rc=$?
  case $rc in 0) echo "LAB the machine is off" ;; 124) echo "LAB still not off after $1 s" ;; *) echo "LAB QEMU did not run ($rc)" ;; esac >>"$case.part"
  [[ $case != keys ]] || kill %%
  tr -d '\r' <"$case.part" >>"$case.log"; rm "$case.part"; }
run "${SECONDS_MAX:-400}"
[[ $case != @(shutdown|busy|hang) ]] || run 200
grep -a 'LAB' "$case.log"

# A check that only looks for what must not be there would also pass where nothing happened, so each case shows first that it did its own part.
must() { if grep -qaE -- "$2" "$case.log"; then echo "ok: $1"; else echo "FAILED: $1"; fi; }
never() { if grep -qaE -- "$2" "$case.log"; then echo "FAILED: $1"; else echo "ok: $1"; fi; }
armed="allow='yes' kernel.panic=10 store=efi_pstore" off="kernel.panic=0 store=\(null\)"
{ case $case in
  loop)
    for n in 1 2 3; do must "start $n: a panic will be kept and restart the PC" "start $n: $armed"; must "start $n: the panic" "start $n: panic"; done
    must "start 4: nothing is armed after three ends in a row" "start 4: allow='no: 3 starts in a row ended without a shutdown' $off"
    [[ $(grep -ac 'tgos-crash-report: saved system-crash-' "$case.log") == 3 ]] && echo "ok: three reports" || echo "FAILED: not three reports"
    must "start 5, after a normal restart: armed again" "start 5: $armed" ;;
  shutdown)
    must "the panic came while a service stopped, when kernel.panic was 0 again" 'start 1: shutdown, kernel.panic=0 .* stopping-[0-9a-f]'; must "the panic" 'start 1: panic'
    must "the next start calls it that" '"title": "This PC crashed while it was shutting down"'; must "without a notice" '"notice": false'; must "and is armed" "start 2: $armed" ;;
  full)
    must "the disk was full" 'start 1: /dev/vda .* 100%'; must "start 2 keeps the dump in the firmware" "start 2: allow='no: disk' $off"
    must "and notes which start it is about" '"crashed": \{"state": "open", "version": "0\.1\.99"'
    must "start 3 has the report" '"title": "This PC crashed and had to restart"'; must "with the version that crashed" '^ +"version": "0\.1\.99"'
    must "with a notice" '"notice": true'; must "and is armed" "start 3: $armed" ;;
  busy)
    must "much was still to be written" 'start 1: Dirty: +[0-9]{6}'; must "the note did not wait for all of it" 'noted that a shutdown began; the disk is busy'
    must "the shutdown was noted" 'start 1: shutdown, .* stopping-[0-9a-f]'; must "the next start is armed" "start 2: $armed"; never "and has no report" '"format": "tgos-problem' ;;
  hang)
    must "the collector hung" 'start 1: the collector hangs'; must "nothing was armed" "start 1: allow='no: the crash of an earlier start could not be read' $off"; must "the shutdown was noted" 'start 1: shutdown, .* stopping-[0-9a-f]'
    must "the next start is armed" "start 2: $armed"; never "and has no report" '"format": "tgos-problem' ;;
  soft)
    must "start 2 has the report" '"title": "This PC crashed and had to restart"'; must "and is armed" "start 2: $armed"
    must "start 3, under the same kernel: nothing is armed, and it says so" "start 3: allow='no: the system was started again without the kernel' $off"
    must "the error before the restart is in a report" '"title": "The system reported an internal error"'; never "nothing lost its version" '^ +"version": ""'
    must "start 4 is armed" "start 4: $armed"; never "and nothing ended suddenly" '"id": "unclean-end' ;;
  off)
    must "the PC went off" 'start 1: goes off'; must "the program ran with no capability" 'CapBnd:.0000000000000000'; must "and with its filter for system calls" 'Seccomp:.2'
    never "the journal could be read" 'the journal could not be read'; must "it says when the PC ran last" '"summary": "It was running until [A-Z][a-z]+ [0-9]+ at about [0-9:]+, then it stopped without shutting down."'
    must "and why it went off" '"title": "This PC stopped because of a hardware error"'; must "with a notice" '"notice": true'; must "and is armed" "start 2: $armed" ;;
  keys)
    must "the keys are set, and SysRq is as the base has it" 'start 1: 29,56,111 5000 16$'; must "two seconds do nothing" 'start 1: still running after two seconds'
    must "nor do seven with a fourth key" 'start 1: still running after a fourth key'; must "nor with the right Ctrl key" 'start 1: still running after the right Ctrl key'
    must "nor do four with the three keys" 'start 1: still running after four seconds'; never "seven do" 'start [123]: the keys did nothing'; must "a shutdown in order" 'start 1: shutdown, .* stopping-[0-9a-f]'; must "and then a start" 'start 2: allow='
    must "a shutdown that hangs" 'start 2: the shutdown hangs'; never "ends when the keys are pressed again" 'start 2: nothing ended it'; must "and the PC starts" 'start 3: allow='
    must "the unit that runs again leaves the keys alone" 'start 3: the unit ran again: 29,56,111$'; must "and they work: not after four seconds" 'start 3: still running after four seconds'; must "but after five" 'start 3: shutdown, .* stopping-[0-9a-f]'
    must "after a second write they do not (why the unit writes once)" 'start 4: the keys did nothing'
    must "after Ctrl+Alt+PrtSc, Ctrl and Alt are enough (a fault of the kernel)" 'start 5: shutdown, '; never "and that was not the lab's own restart" 'start 5: Ctrl and Alt did nothing'; must "or the three keys are dead (the same fault)" 'start 6: the keys did nothing'
    must "where the console reads the keyboard, a restart" 'start 7: shutdown, '; never "that comes sooner, from systemd" 'start 7: still running after four seconds' ;;
esac; } | tee -a "$case.log"
! grep -qa '^FAILED' "$case.log"
