#!/usr/bin/bash
# Case I, E-377 (PR 221; VIRTUAL): the tgos-posture word that TGOS's initrd measures into PCR 11 (D-180) and K-13. tgos-dev from SNAP
# (the build SHA first, migrated, pinned).
#   I1. a protected start with the emulated IOMMU (vm-start.sh --iommu on: -device intel-iommu,intremap=on,caching-mode=on): the word
#       in `journalctl -b -u tgos-measure-deployment` and in /run/log/systemd/tpm2-measure.log between enter-initrd and leave-initrd;
#       `tgos status` and K-13
#   I2. one protected start without the emulated IOMMU (--iommu off): expected iommus=0 and K-13 fail
export HOME=/root; set +e; set -u
SHA=${SHA:?}; S7=${SHA:0:7}; SRC=/srv/tgos-lab/work/dev-$S7-src; RUN=/srv/tgos-lab/run; VM=tgos-dev; SNAP=${SNAP:?}
EV=/srv/tgos-lab/work/dev-$S7-evidence/caseI
cd $SRC && source lab/lib.sh && set +e && set -u; source $RUN/cb3-lib.sh
export LAB_MEM_RESERVE_MB=25395 LAB_VM_MIN_MB=6144
pgrep -f "^qemu-system-x86_64 -name tgos-" >/dev/null && { echo "!! a lab VM runs"; exit 1; }
mkdir -p $EV; trap 'echo; echo "STOPPED EARLY"; lab/vm-stop.sh "$VM" --force 2>&1 | tail -1' EXIT
rec() {  # LABEL
  vssh 'sudo bash -s' >$EV/$1.txt 2>&1 <<'EOS'
echo "# boot $(tr -d - </proc/sys/kernel/random/boot_id), uptime $(cut -d' ' -f1 /proc/uptime)"; echo "## /proc/cmdline"; cat /proc/cmdline
echo "## tgos-measure-deployment (this start)"; journalctl -b -o short-monotonic --no-pager -u tgos-measure-deployment | grep -v '^-- '
echo "## /run/log/systemd/tpm2-measure.log: PCR 11, from enter-initrd to leave-initrd"
python3 -I - <<'PY'
import json
recs, inside = [], False
for line in open("/run/log/systemd/tpm2-measure.log", encoding="utf-8", errors="replace"):
    line = line.strip().lstrip("\x1e")
    if not line: continue
    try: r = json.loads(line)
    except ValueError: print("unreadable:", line[:120]); continue
    s = (r.get("content") or {}).get("string") or ""
    if r.get("pcr") == 11 and s == "enter-initrd": inside = True
    if inside and r.get("pcr") == 11: print(f"pcr 11: {s}")
    if r.get("pcr") == 11 and s == "leave-initrd": break
PY
echo "## /sys/class/iommu"; ls /sys/class/iommu 2>&1
echo "## the IOMMU groups' types"; for g in /sys/kernel/iommu_groups/*; do echo "$(basename $g) $(cat $g/type 2>/dev/null)"; done 2>&1 | sort -n | head -40
echo "## tgos status"; tgos status; echo "exit $?"
echo "## K-13 (tgos status --json)"; tgos status --json | python3 -I -c 'import json,sys; d=json.load(sys.stdin); print(json.dumps([c for c in d["checks"] if c["id"].startswith(("K-13","K-11"))], indent=1))'
EOS
  grep -E "measuring 'tgos-posture|^pcr 11: tgos-posture|^exit |\"status\"|\"id\"" $EV/$1.txt | cut -c1-260; }
step "I1. a protected start with the emulated IOMMU"
lab/vm-stop.sh "$VM" >/dev/null 2>&1; lab/vm-snapshot.sh "$VM" revert $SNAP 2>&1 | tail -1; [[ ${PIPESTATUS[0]} == 0 ]] || exit 1
lab/vm-start.sh "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1; vssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1
rec I1-iommu
step "I2. a protected start without the emulated IOMMU (expected: iommus=0, K-13 fail)"
lab/vm-stop.sh "$VM" 2>&1 | tail -1; lab/vm-start.sh "$VM" --sb on --tpm on --iommu off --wait-ssh 600 2>&1 | tail -1
vssh 'timeout 300 systemctl is-system-running --wait' 2>&1 | tail -1; rec I2-no-iommu
grep -o "iommus=[0-9?]*" $EV/I1-iommu.txt | head -1 | sed 's/^/I1: /'; grep -o "iommus=[0-9?]*" $EV/I2-no-iommu.txt | head -1 | sed 's/^/I2: /'
lab/vm-stop.sh "$VM" 2>&1 | tail -1; trap - EXIT; echo "##### caseI done $(date -u +%T)"
