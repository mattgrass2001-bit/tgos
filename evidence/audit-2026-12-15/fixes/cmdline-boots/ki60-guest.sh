#!/usr/bin/bash
# In the guest, as root: make a one-shot GRUB entry ki60-N = the default deployment's General line (from TGOS's custom.cfg) plus WORDS, written into
# a BLS file as a person would type them after 'e' in GRUB (blscfg puts the options into a GRUB 'linux' command, which GRUB's own parser reads).
# usage: ki60-guest.sh N WORDS-BASE64
set -euo pipefail
N=$1; WORDS=$(printf %s "$2" | base64 -d)
python3 - "$N" "$WORDS" <<'PY'
import re, sys, glob
n, words = sys.argv[1], sys.argv[2]
ents = []
for p in glob.glob("/boot/loader/entries/*.conf"):
    t = open(p).read()
    if "tgos.mode=protected" in t and "ki60-" not in p:
        v = re.search(r"^version\s+(\d+)", t, re.M); ents.append((int(v.group(1)) if v else -1, p, t))
ver, path, text = max(ents)
cfg = open("/boot/grub2/custom.cfg").read()
m = re.search(r"menuentry [^\n]*--id tgos-general-0 [^\n]*\{(.*?)\n\}", cfg, re.S)
lin = re.search(r"^\s*linux\s+(\S+)\s+(.*)$", m.group(1), re.M)
general = lin.group(2).strip()
out = []
for l in text.splitlines():
    if l.startswith("title "): l = f"title KI-60 case {n}"
    elif l.startswith("options "): l = "options " + general + " " + words
    elif l.startswith("id "): continue
    out.append(l)
open(f"/run/ki60-{n}.conf", "w").write("\n".join(out) + "\n")
print(f"base entry: {path.rsplit('/',1)[-1]} (version {ver}); General line from custom.cfg tgos-general-0; the kernel there: {lin.group(1)}")
print("one-shot entry options:", "options " + general + " " + words)
PY
unshare -m --propagation private sh -c "mount -o remount,rw /boot && install -m 0644 /run/ki60-$N.conf /boot/loader/entries/ki60-$N.conf && grub2-reboot ki60-$N && grub2-editenv list"
