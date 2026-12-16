#!/usr/bin/bash
# E-206 (VIRTUAL): the clock section's %onerror (PR 119, E-226, KI-51) during an installation next to Windows (lab/beside-windows-test.sh),
# on the unattended ISO that e206-build.sh made from dev. One run for each case:
#   A  an error after Anaconda's clock step: `%post --erroronfail` / `exit 1` / `%end` right before the clock section's %post, in a copy of the ISO
#   B  an error before it: `%pre-install --erroronfail` / `exit 1` / `%end` appended to the kickstart (the test's KICKSTART-FRAGMENT).
#      Not `%pre`, as first planned: in Anaconda 45.30 a failing %pre ends Anaconda before its error handler exists, so no %onerror runs at
#      all (pyanaconda/kickstart.py, AnacondaKSScript.run; bin/anaconda: run_pre_scripts before display.setup_display and
#      initExceptionHandling; review of this script, finding 0). %pre-install runs in the installation queue after the disks are set up and
#      before the payload and Anaconda's clock step, and fails the same way as a %post.
# Both cases also append a %onerror that prints to ttyS0 what is to be seen: it comes after TGOS's %onerror (clock.ks, earlier in the file) and
# before the lab's own, which powers the VM off. The lab's unattended kickstart says `timezone Europe/Berlin` (UTC+1 in December) without --utc.
# The EFI partition is made here: a test file where Windows' boot loader would be, no Microsoft software (as evidence/fixes/real-pc/installer/tools/disk.sh).
# The VM `clock-onerror` is new; the test deletes and makes it again for each case.
export HOME=/root; set -u
C=/srv/tgos-lab/work/dev-checkout; cd $C
ISO=$(ls /srv/tgos-lab/images/e206/*-e206-LAB-unattended.iso | head -1)
W=/srv/tgos-lab/work/e206; VM=clock-onerror; B=/srv/tgos-lab/build/beside-windows/$VM
CLOCKPOST='%post --nochroot --log=/mnt/sysroot/root/tgos-ks-clock.log'
rm -rf $W; mkdir -p $W
echo "##### $(date -u +%T) checkout $(git rev-parse --short HEAD); ISO $(basename "$ISO") ($(sha256sum "$ISO" | cut -c1-16)); lab/beside-windows-test.sh $(sha256sum lab/beside-windows-test.sh | cut -c1-16)"

echo "##### the EFI partition: 100 MB FAT32, a test file as EFI/Microsoft/Boot/bootmgfw.efi"
truncate -s 100M $W/esp.img && mkfs.vfat -F 32 -n SYSTEM $W/esp.img >/dev/null
echo "a test file of the TGOS lab, not Windows" >$W/bootmgfw.efi
mmd -i $W/esp.img ::/EFI ::/EFI/Boot ::/EFI/Microsoft ::/EFI/Microsoft/Boot
mcopy -i $W/esp.img $W/bootmgfw.efi ::/EFI/Microsoft/Boot/bootmgfw.efi
mcopy -i $W/esp.img $W/bootmgfw.efi ::/EFI/Boot/bootx64.efi
mdir -i $W/esp.img -/ -b ::/

cat >$W/print.ks <<'KS'
%onerror
{ echo; echo "E206-ONERROR"
  echo "--- /tmp/tgos-ks-clock-onerror.log:"; cat /tmp/tgos-ks-clock-onerror.log 2>&1
  echo "--- read together: chip $(cat /sys/class/rtc/rtc0/date) $(cat /sys/class/rtc/rtc0/time) | date -u $(date -u '+%F %T') | chip seconds $(cat /sys/class/rtc/rtc0/since_epoch) | date seconds $(date -u +%s)"
  echo "--- the new system's /etc/adjtime: $(tr '\n' ' ' </mnt/sysroot/etc/adjtime 2>&1)"
  echo "--- the new system's /etc/localtime: $(readlink /mnt/sysroot/etc/localtime 2>&1)"
  echo "--- the clock section's log /mnt/sysroot/root/tgos-ks-clock.log: $(ls /mnt/sysroot/root/tgos-ks-clock.log 2>&1)"
  echo "--- /run/tgos-clock-onerror-ran: $(ls /run/tgos-clock-onerror-ran 2>&1)"
  echo "--- /tmp/program.log, hwclock --systohc lines (Anaconda's write): $(grep -c -E 'Running\.\.\. hwclock .*--systohc' /tmp/program.log)"
  echo "--- /tmp/program.log, all hwclock lines:"; grep -n hwclock /tmp/program.log | cut -c1-200
  mark() { cat /tmp/program.log /tmp/ks-script-*.log /mnt/sysroot/tmp/ks-script-*.log 2>/dev/null | grep -c "$1"; }
  echo "--- the injected failure ran: A $(mark E206-INJECTED-FAILURE-A), B $(mark E206-INJECTED-FAILURE-B)"
  echo "--- /tmp/program.log, the kickstart scripts run:"; grep -n -E "ks-script|Running kickstart|%(pre|post|onerror)" /tmp/program.log | cut -c1-200 | tail -30
  echo "--- /tmp/anaconda.log, the kickstart scripts and the clock tasks:"; grep -n -E "ks-script|kickstart script|Hardware ?Clock|ConfigureHardwareClock|ConfigureTimezone|hwclock" /tmp/anaconda.log | cut -c1-200 | tail -30
  echo "E206-ONERROR-END"; } >/dev/ttyS0 2>&1
%end
KS

run_case() {  # run_case NAME ISO FRAGMENT
  echo; echo "##### $(date -u +%T) case $1: lab/beside-windows-test.sh $VM esp.img clean $(basename "$2") $(basename "$3")"
  bash lab/beside-windows-test.sh $VM $W/esp.img clean "$2" "$3" >$W/case$1.out 2>&1; echo "beside-windows-test exit $?"
  tail -60 $W/case$1.out
  cp $B/serial.txt $W/case$1-serial.txt 2>/dev/null; cp $B/osbuild.ks $W/case$1-osbuild.ks 2>/dev/null
  echo "--- the E206 block of case $1's serial output:"; sed -n '/^E206-ONERROR$/,/^E206-ONERROR-END$/p' $W/case$1-serial.txt | cut -c1-220
}

echo "##### case A's ISO: the failing %post right before the clock section's %post"
xorriso -osirrox on -indev "$ISO" -extract /osbuild.ks $W/a.ks 2>/dev/null; chmod u+w $W/a.ks
python3 -I - $W/a.ks "$CLOCKPOST" <<'PY'
import sys
p, line = sys.argv[1], sys.argv[2] + "\n"
t = open(p).read()
assert t.count(line) == 1, f"the clock section's %post is in the kickstart {t.count(line)} times"
open(p, "w").write(t.replace(line, "%post --erroronfail\necho E206-INJECTED-FAILURE-A\nexit 1\n%end\n" + line))
PY
grep -n -B4 -A1 -F "$CLOCKPOST" $W/a.ks
xorriso -indev "$ISO" -outdev $W/caseA.iso -boot_image any replay -map $W/a.ks /osbuild.ks >$W/caseA-xorriso.log 2>&1 || { tail $W/caseA-xorriso.log; echo "!! case A's ISO"; exit 1; }
run_case A $W/caseA.iso $W/print.ks
rm -f $W/caseA.iso

printf '%%pre-install --erroronfail\necho E206-INJECTED-FAILURE-B\nexit 1\n%%end\n' >$W/b.ks; cat $W/print.ks >>$W/b.ks
echo "##### case B's fragment:"; head -4 $W/b.ks
run_case B "$ISO" $W/b.ks

echo; echo "##### the checks"
pass=0; fail=0
ok() { echo "PASS: $1"; pass=$((pass+1)); }; no() { echo "FAIL: $1"; fail=$((fail+1)); }
blk() { sed -n '/^E206-ONERROR$/,/^E206-ONERROR-END$/p' $W/case$1-serial.txt; }
off() { blk $1 | sed -n 's/.*chip seconds \([0-9]*\) | date seconds \([0-9]*\).*/\1 \2/p' | head -1 | awk '{print $1-$2}'; }
for c in A B; do blk $c | grep -q '^E206-ONERROR-END' && ok "case $c: the printing %onerror ran" || no "case $c: no E206 block in the serial output"; done
blk A | grep -q 'the new system takes the clock chip for LOCAL' && ok "A: TGOS's %onerror found LOCAL in the new system's /etc/adjtime" || no "A: no LOCAL line"
blk A | grep -q 'as the new system expects it' && ok "A: the log ends with \"... as the new system expects it\"" || no "A: the chip was not set"
oa=$(off A); br=$(blk A | sed -n "s/^TGOS: is the installer's clock right? //p" | head -1)
case "$br" in 'it comes from the network'|'somebody has set it') want=3600 ;; nobody*) want=0 ;; *) want= ;; esac
echo "A: the section's answer to 'is the installer's clock right?': ${br:-?}; chip minus date -u: ${oa:-?} s, expected ${want:-?} (3600: Europe/Berlin in December; 0: the chip went on from its own start, which QEMU keeps on UTC)"
[[ -n "$oa" && -n "$want" ]] && (( oa >= want - 5 && oa <= want + 5 )) && ok "A: the chip is ${want} s away from date -u, as that branch writes it" || no "A: the chip is not where that branch puts it"
blk A | grep -q 'the injected failure ran: A [1-9][0-9]*, B 0$' && ok "A: the injected %post failed (its mark is in program.log)" || no "A: the injected %post's mark is not in program.log"
blk A | grep -q 'tgos-ks-clock.log: ls: cannot access' && ok "A: the clock section's %post did not run (its log is not there)" || no "A: the clock section's log exists"
blk B | grep -q 'the new system does not take the clock chip for local time: the chip is left as it is' && ok "B: the log says the chip is left as it is" || no "B: not the expected line"
blk B | grep -q 'the injected failure ran: A 0, B [1-9][0-9]*$' && ok "B: the injected %pre-install failed (its mark is in program.log)" || no "B: the injected %pre-install's mark is not in program.log"
nb=$(blk B | sed -n "s/^--- \/tmp\/program.log, hwclock --systohc lines (Anaconda's write): \([0-9]*\)$/\1/p"); echo "B: Anaconda's writes of the chip (hwclock --systohc) in /tmp/program.log: ${nb:-?}"
[[ "$nb" == 0 ]] && ok "B: Anaconda did not write the chip (no hwclock --systohc)" || no "B: hwclock --systohc in /tmp/program.log"
ob=$(off B); echo "B: chip minus date -u: ${ob:-?} s (untouched: QEMU's chip runs on UTC)"
[[ -n "$ob" ]] && (( ob >= -5 && ob <= 5 )) && ok "B: the chip is untouched (on UTC, within 5 s of date -u)" || no "B: the chip is not on UTC"
echo "RESULT: $( ((fail == 0)) && echo PASS || echo FAIL) ($pass passed, $fail failed)"
"$C/lab/vm-stop.sh" $VM --force >/dev/null 2>&1 || true
echo "##### e206 done $(date -u +%T)"
