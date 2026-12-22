#!/usr/bin/bash
# E-252 (KI-149, VIRTUAL): what Fedora 45's GRUB in the lab VM does, under Secure Boot, at its own command line and editor.
# tgos-dev from m6-protected-0.1.8 (its ESP's shim and GRUB are 0.1.8's: Fedora 45 shim 16.1-7, grub2-efi-x64 2.12-83.fc45).
# The keys go in through QEMU's keyboard (vm-display.py, as a person at the PC would type); GRUB's text output is also on the serial
# console (OVMF mirrors the firmware console there), and a picture is taken after each step.
#   1. at GRUB's menu: `c`; `terminal_output` (the terminals GRUB has); `insmod gfxterm`; `terminal_output gfxterm`; then back to `console`
#   2. `normal_exit`: is there a `grub rescue>` prompt? there: `ls`, `set`
#   3. after a reset, the menu again: `e` on the default protected entry, the `initrd` line emptied (ctrl-a, ctrl-k), ctrl-x: where the
#      start stops (expected: the kernel cannot mount its root without the initrd, before any user space or attestation)
export HOME=/root; cd /srv/tgos-lab/work/dev-checkout; source lab/lib.sh; set +e; set -u
export LAB_MEM_RESERVE_MB=25395 LAB_VM_MIN_MB=6144
VM=tgos-dev; SNAP=m6-protected-0.1.8; EV=/srv/tgos-lab/work/e252-evidence-$(date -u +%Y%m%dT%H%M%SZ); SER=$LAB_VMS/$VM/logs/serial.log
D="python3 lab/vm-display.py $VM"; mkdir -p $EV; echo "evidence: $EV"
gssh() { lab/vm-ssh.sh "$VM" "$@"; }
step() { echo; echo "=================== [$(date -u +%H:%M:%SZ)] $*"; }
mark() { stat -c %s "$SER"; }   # a byte offset: text written before it never matches again (GRUB leaves its lines unfinished)
console_since() { tail -c +$(( $1 + 1 )) "$SER" | sed 's/\x1b\[[0-9;?]*[A-Za-z]//g; s/\x1b\][^\x1b\x07]*\(\x07\|\x1b\\\)//g' | tr -d '\r'; }
qmp() { python3 -I - "$LAB_VMS/$VM/run/qmp.sock" "$1" <<'PY'
import json, socket, sys
s = socket.socket(socket.AF_UNIX); s.connect(sys.argv[1]); f = s.makefile("rw"); f.readline()
f.write(json.dumps({"execute": "qmp_capabilities"}) + "\n"); f.flush(); f.readline()
f.write(json.dumps({"execute": sys.argv[2]}) + "\n"); f.flush(); print(sys.argv[2] + ":", f.readline().strip()[:60])
PY
}
menu() {  # MARK: wait (up to 120 s) for a new firmware start and then GRUB's menu after byte MARK, then stop its countdown
  for _ in $(seq 240); do console_since "$1" | sed -n '/BdsDxe: starting/,$p' | grep -q "Press enter to boot" && break; sleep 0.5; done
  console_since "$1" | sed -n '/BdsDxe: starting/,$p' | grep -q "Press enter to boot" || { echo "!! no GRUB menu"; return 1; }
  $D key down wait 0.5 key up wait 1 | tail -1
}
pgrep -f "^qemu-system-x86_64 -name tgos-" >/dev/null && { echo "!! another lab VM runs"; exit 1; }
trap 'echo; echo "STOPPED EARLY"; lab/vm-stop.sh "$VM" 2>&1 | tail -1' EXIT

step "the VM from $SNAP; the GRUB on its ESP"
lab/vm-stop.sh "$VM" >/dev/null 2>&1 || true
lab/vm-snapshot.sh "$VM" revert "$SNAP" 2>&1 | tail -1; [[ ${PIPESTATUS[0]} == 0 ]] || exit 1
lab/vm-start.sh "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1
gssh 'timeout 300 systemctl is-system-running --wait; mokutil --sb-state; rpm -q grub2-efi-x64 shim-x64; sudo sha256sum /boot/efi/EFI/fedora/grubx64.efi /boot/efi/EFI/fedora/shimx64.efi | cut -c1-80; grep -o "tgos.mode=[a-z]*" /proc/cmdline
  sudo grep -nE "terminal|gfx|theme|menu_auto_hide|timeout|fallback" /boot/grub2/grub.cfg /boot/grub2/custom.cfg /boot/grub2/user.cfg /boot/grub2/console.cfg /boot/efi/EFI/fedora/grub.cfg 2>&1 | cut -c1-200 | head -40; sudo grub2-editenv list' 2>&1 | tee $EV/0-vm.txt

step "1. GRUB's command line: the terminals, insmod gfxterm, terminal_output gfxterm"
L0=$(mark); gssh 'sudo systemctl reboot' >/dev/null 2>&1
menu "$L0" || exit 1
$D shot $EV/1a-menu.png | tail -1
$D type c wait 2 shot $EV/1b-command-line.png | tail -1
$D type "terminal_output" key ret wait 2 shot $EV/1c-terminal_output.png | tail -1
$D type "terminal_input" key ret wait 2 shot $EV/1d-terminal_input.png | tail -1
$D type "insmod gfxterm" key ret wait 2 shot $EV/1e-insmod-gfxterm.png | tail -1
$D type "terminal_output gfxterm" key ret wait 3 shot $EV/1f-terminal_output-gfxterm.png | tail -1
$D type "terminal_output" key ret wait 2 shot $EV/1g-terminal_output-after.png | tail -1
$D type "terminal_output console" key ret wait 2 shot $EV/1h-back-to-console.png | tail -1
console_since "$L0" >$EV/1-console.txt

step "2. normal_exit"
L1=$(mark)
$D type "normal_exit" key ret wait 3 shot $EV/2a-normal_exit.png | tail -1
$D type "ls" key ret wait 2 shot $EV/2b-ls.png | tail -1
$D type "set" key ret wait 2 shot $EV/2c-set.png | tail -1
$D type "insmod normal" key ret wait 2 type "normal" key ret wait 3 shot $EV/2d-insmod-normal.png | tail -1
console_since "$L1" >$EV/2-console.txt

step "3. a reset; the default protected entry with its initrd line emptied"
L2=$(mark); qmp system_reset
menu "$L2" || exit 1
$D shot $EV/3a-menu.png | tail -1
$D type e wait 2 shot $EV/3b-editor.png | tail -1
$D key down wait 0.3 key down wait 0.3 key down wait 0.3 key down wait 0.5 shot $EV/3c-cursor.png | tail -1
echo "(the picture 3c must show the cursor on the initrd line before it is emptied: checked by eye after the run)"
$D key ctrl-a wait 0.3 key ctrl-k wait 1 shot $EV/3d-initrd-line-emptied.png | tail -1
console_since "$L2" | grep -q "Emacs-like screen editing" || { echo "!! GRUB's editor did not open (see 3b)"; exit 1; }
L3=$(mark)
$D key ctrl-x | tail -1
sleep 90
$D shot $EV/3e-after-90-s.png | tail -1
console_since "$L3" >$EV/3-console.txt
echo "--- the console after ctrl-x:"
grep -q "Booting a command list" $EV/3-console.txt && echo "GRUB ran the edited entry (\"Booting a command list\")" || echo "!! GRUB did not run the edited entry"
grep -aE "VFS: |Kernel panic|error:|Run /init|Unable to mount|Cannot open root|systemd\[1\]" $EV/3-console.txt | cut -c1-200 | head -10
gssh true >/dev/null 2>&1 && echo "!! ssh answers: a system came up" || echo "no ssh within 90 s"
trap - EXIT
lab/vm-stop.sh "$VM" 2>&1 | tail -1
echo "##### e252 done $(date -u +%T)"
