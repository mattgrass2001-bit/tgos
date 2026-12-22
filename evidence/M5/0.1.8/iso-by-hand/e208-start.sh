#!/usr/bin/bash
# E-208: a fresh VM `iso-hand` with one empty 64 GB disk, started from the released 0.1.8 installer ISO, the file the release run recorded
# (Secure Boot on with Microsoft's keys only, a software TPM, an emulated IOMMU, as handoff-8a; a USB tablet for the mouse of lab/vm-display.py).
# A generated password for the installer's user page goes into $W/password (0600); it is typed with `vm-display.py typefile` and never printed.
set -euo pipefail; export HOME=/root; cd /srv/tgos-lab/work/dev-checkout; source lab/lib.sh
VM=iso-hand; ISO=/srv/tgos-lab/images/tgos/tgos-45.20261207-tgos.0.1.8-x86_64-installer.iso; W=/srv/tgos-lab/work/iso-hand
mkdir -p $W/pictures; chmod 700 $W
echo "##### $(date -u +%T) ISO $(basename $ISO): $(stat -c %s $ISO) bytes, sha256 $(sha256sum $ISO | cut -d' ' -f1)"
[[ ! -d "$(vm_dir $VM)" ]] || { echo "!! VM $VM exists already"; exit 1; }
[[ -s $W/password ]] || python3 -I -c 'import secrets, string; print("Tg" + "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(14)) + "7")' >$W/password
chmod 600 $W/password
lab/vm-create.sh $VM --size 64G --mem 4096 --cpus 4
lab/vm-start.sh $VM --sb on --tpm on --iommu on --cdrom "$ISO" --extra "-device qemu-xhci -device usb-tablet"
echo "##### $(date -u +%T) started"
