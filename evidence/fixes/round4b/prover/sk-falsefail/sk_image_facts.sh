#!/bin/bash
# Skeptic (falsefail lens), READ-ONLY facts from the TGOS 0.1.1 images. Every container is --rm, --pull=never,
# --network=none and unprivileged; nothing in the images, the podman storage or the lab is modified.
# Run as root inside tgos-lab:  bash evidence/fixes/round3/skeptic/falsefail/sk_image_facts.sh
set -u
echo "== $(date -u)"
for img in localhost/tgos:dev2 localhost/tgos-nvidia:dev; do
echo
echo "################ $img  ($(podman image inspect --format '{{.Id}}' "$img" | cut -c1-12))"
podman run --rm --pull=never --network=none "$img" bash -c '
  echo "## packages"; rpm -q bootupd grub2-efi-x64 shim-x64 mokutil greenboot 2>&1
  echo "## bootloader-update.service: is-enabled=$(systemctl is-enabled bootloader-update.service 2>&1)"
  ls -l /usr/lib/systemd/system/*.wants/bootloader-update.service /etc/systemd/system/*.wants/bootloader-update.service 2>/dev/null
  grep -rn "bootloader-update" /usr/lib/systemd/system-preset/ /etc/systemd/system-preset/ 2>/dev/null
  grep -v "^#" /usr/lib/systemd/system/bootloader-update.service | grep -v "^$"
  echo "## bootupd payload: $(cat /usr/lib/bootupd/updates/EFI.json)"
  echo "## ESP payload in the image"; find /usr/lib/bootupd/updates /usr/lib/efi -type f -iname "*.efi" 2>/dev/null | sort
  echo "## who could put initcall_blacklist / amd_iommu=on / ima_hash on the default (protected) entry:"
  grep -rIn -E "initcall_blacklist|amd_iommu=on|ima_hash" /usr/libexec /usr/bin /usr/sbin /usr/share/ublue-os /usr/lib/bootc /usr/lib/ostree /usr/lib/systemd/system /usr/share/bazzite* /etc/default 2>/dev/null | cut -c1-220 | head -20
  echo "## kargs.d"; ls /usr/lib/bootc/kargs.d/; grep -h kargs /usr/lib/bootc/kargs.d/*.toml | cut -c1-300
  echo "## where tgos status reads the GRUB allowlist from (the deployment /usr copy)"
  /usr/bin/python3 -I -c "import sys; sys.path.insert(0, \"/usr/lib/tgos/src\"); import tgos; from tgos.policy import measured; from tgos.policy.wellknown import WellKnownKeys; wk = WellKnownKeys.load(); g = measured.grub_allowlist_for(wk); print(\"tgos\", tgos.__version__, \"| shim allowlist:\", wk.shims.source, len(wk.shims), \"| GRUB allowlist:\", g.source, [b.version for b in g.builds])"
  echo "## Authenticode SHA-256 of the image GRUB (what shim extends into PCR 4) vs that allowlist"
  /usr/bin/python3 -I - <<PY
import hashlib, struct, sys, glob
sys.path.insert(0, "/usr/lib/tgos/src")
from tgos.policy import measured
from tgos.policy.wellknown import WellKnownKeys
def authenticode(d):
    pe = struct.unpack_from("<I", d, 0x3C)[0]; magic = struct.unpack_from("<H", d, pe + 24)[0]
    cks = pe + 24 + 64; dd = pe + 24 + (96 if magic == 0x10B else 112); sec = dd + 4 * 8
    hdr = struct.unpack_from("<I", d, pe + 24 + 60)[0]
    h = hashlib.sha256(); h.update(d[:cks]); h.update(d[cks + 4:sec]); h.update(d[sec + 8:hdr])
    nsec = struct.unpack_from("<H", d, pe + 6)[0]; opt = struct.unpack_from("<H", d, pe + 20)[0]; s = pe + 24 + opt
    secs = sorted((struct.unpack_from("<I", d, s + 40 * i + 20)[0], struct.unpack_from("<I", d, s + 40 * i + 16)[0]) for i in range(nsec))
    done = hdr
    for ptr, size in secs:
        if size: h.update(d[ptr:ptr + size]); done = max(done, ptr + size)
    certsz = struct.unpack_from("<I", d, sec + 4)[0]
    if len(d) > done: h.update(d[done:len(d) - certsz])
    return h.hexdigest()
g = measured.grub_allowlist_for(WellKnownKeys.load())
for f in sorted(glob.glob("/usr/lib/efi/**/grubx64.efi", recursive=True) + glob.glob("/usr/lib/bootupd/updates/**/grubx64.efi", recursive=True)):
    a = authenticode(open(f, "rb").read()); m = g.match(a)
    print(f, a[:16], "->", m.label if m else "NOT LISTED")
PY
  echo "## mokutil: duplicate-import handling and MokManager trigger variables in shim/MokManager"
  mokutil --version 2>&1 | head -1
  strings -e l $(find /usr/lib/efi /usr/lib/bootupd/updates -name shimx64.efi 2>/dev/null | head -1) 2>/dev/null | grep -x -E "Mok(New|SB|PW|Auth|Del|XNew|XDel|ListTrustedNew|PolicyNew|DBState|IgnoreDB|Timeout)|.*mmx64.efi" | sort -u | tr "\n" " "; echo
'
done
