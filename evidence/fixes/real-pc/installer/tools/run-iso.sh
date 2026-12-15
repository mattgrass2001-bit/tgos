#!/usr/bin/env bash
# run-iso.sh VM ISO [BASE-DISK] [ZONE] [EXTRA-QEMU-ARGS]: a lab VM whose clock chip says the local time of ZONE (default America/Chicago; UTC0 = UTC), started from ISO, with a recorder of
# what the chip says (rtc-watch.py -> VM.rtc.log). (VIRTUAL)
set -euo pipefail
VM="${1:?VM}"; ISO="${2?ISO, or an empty word to start from the disk}"; DISK="${3:-}"; ZONE="${4:-America/Chicago}"; MORE="${5:-}"
HERE=/srv/tgos-lab/work/installer; REPO=/work/tgos; DIR=/srv/tgos-lab/vms/$VM
[[ "$VM" == inst-* ]] || { echo "only VMs of the section installer"; exit 1; }
free -m | sed -n 2p; echo "memory of the lab: $(( $(cat /sys/fs/cgroup/memory.current) / 1048576 )) MiB (with the file cache)"
if [[ ! -d "$DIR" ]]; then
  if [[ -n "$DISK" ]]; then "$REPO/lab/vm-create.sh" "$VM" --base "$DISK" --size 112G --mem 3072 --cpus 4
  else "$REPO/lab/vm-create.sh" "$VM" --size 100G --mem 3072 --cpus 4; fi
fi
base=$(TZ=$ZONE date +%FT%T)
SB="${SB:-on}"
"$REPO/lab/vm-start.sh" "$VM" --sb "$SB" --tpm on --iommu on ${ISO:+--cdrom "$ISO"} --boot "${BOOT:-cdrom}" \
  --extra "-device qemu-xhci -device usb-tablet -rtc base=$base -qmp unix:$DIR/run/qmp2.sock,server=on,wait=off $MORE"
echo "$(date -u +%FT%TZ) started, chip $base ($ZONE), Secure Boot $SB, $(basename "$ISO")" | tee -a "$HERE/$VM.rtc.log"
nohup python3 "$HERE/rtc-watch.py" "$DIR/run/qmp2.sock" "$HERE/$VM.rtc.log" >/dev/null 2>&1 &
sleep 2; tail -2 "$HERE/$VM.rtc.log"
