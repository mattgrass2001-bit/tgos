#!/usr/bin/env bash
# case.sh NAME SB EXTRA DISK-OPTIONS... -- DISPLAY-COMMANDS: one case in the small VM menu-mini, each time with a new disk (small-disk.py) and a new NVRAM, in which the key is not enrolled.
#   SB on|off; EXTRA more words for QEMU; the DISPLAY-COMMANDS are those of lab/vm-display.py, @P is the folder for the pictures.
#   PENDING=1: a request to enroll the key is waiting, as after an installation. SCREEN=640x480: the firmware's text screen then has 80 x 25 characters.
# The VM is made once and then reset by writing its files anew; nothing is deleted.
set -euo pipefail
name=$1; sb=$2; extra=$3; shift 3; opts=(); while [[ $1 != -- ]]; do opts+=("$1"); shift; done; shift
export M=${M:-/srv/tgos-lab/work/menu}; HERE=$(cd "$(dirname "$0")" && pwd); P=$M/pic/$name; V=/srv/tgos-lab/vms/menu-mini; mkdir -p "$P"; cd "${REPO:-/work/tgos}/lab"
[[ ! -d $V ]] || ./vm-stop.sh menu-mini --force >/dev/null 2>&1 || true
python3 "$HERE/small-disk.py" "$M/small.qcow2" "${opts[@]}"
if [[ ! -d $V ]]; then
  ./vm-create.sh menu-mini --base "$M/small.qcow2" --size 2G --mem 1024 --cpus 2 2>/dev/null; cp "$V/vars-sb.qcow2" "$V/vars-sb.new"; cp "$V/vars-nosb.qcow2" "$V/vars-nosb.new"
else
  qemu-img create -q -f qcow2 -F qcow2 -b "$M/small.qcow2" "$V/disk.qcow2" 2G; cp "$V/vars-sb.new" "$V/vars-sb.qcow2"; cp "$V/vars-nosb.new" "$V/vars-nosb.qcow2"
fi
setvars() { virt-fw-vars --input "$V/vars-sb.qcow2" --output "$M/vars-set.qcow2" --set-json "$1" 2>&1 | tail -1; cp "$M/vars-set.qcow2" "$V/vars-sb.qcow2"; }
if [[ -n ${PENDING:-} ]]; then
  ./vm-start.sh menu-mini --sb on 2>/dev/null; sleep 12; ./vm-stop.sh menu-mini --force 2>/dev/null          # the first start of a new disk makes the firmware's boot entry
  python3 - "$M" <<'PY'
import hashlib, json, struct, sys, uuid
m = sys.argv[1]
cert, shim = open(m + "/bootfiles/akmods-ublue.der", "rb").read(), "605dab50-e046-4300-abb6-3dd810dd8b23"
new = uuid.UUID("a5c059a1-94e4-4aa7-87b5-ab155c2bf072").bytes_le + struct.pack("<III", 28 + 16 + len(cert), 0, 16 + len(cert)) + uuid.UUID(shim).bytes_le + cert        # an EFI_SIGNATURE_LIST
auth = hashlib.sha256(new + "universalblue".encode("utf-16-le")).digest()                                      # Universal Blue's published password, in shim's simplest form
json.dump({"version": 2, "variables": [{"name": n, "guid": shim, "attr": 7, "data": d.hex()} for n, d in (("MokNew", new), ("MokAuth", auth))]}, open(m + "/pending.json", "w"))
PY
  setvars "$M/pending.json"
fi
if [[ -n ${SCREEN:-} ]]; then
  python3 - "$M" "$SCREEN" <<'PY'
import json, struct, sys
size = struct.pack("<II", *map(int, sys.argv[2].split("x")))                                                   # OVMF's preferred resolution
json.dump({"version": 2, "variables": [{"name": "PlatformConfig", "guid": "7235c51c-0c80-4cab-87ac-3b084a6304b1", "attr": 3, "data": size.hex()}]}, open(sys.argv[1] + "/screen.json", "w"))
PY
  setvars "$M/screen.json"
fi
stat -c %s "$V/logs/serial.log" 2>/dev/null >"$M/serial-from" || echo 0 >"$M/serial-from"
./vm-start.sh menu-mini --sb "$sb" ${extra:+--extra "$extra"}
args=(); for a in "$@"; do args+=("${a//@P/$P}"); done; ./vm-display.py menu-mini "${args[@]}"
