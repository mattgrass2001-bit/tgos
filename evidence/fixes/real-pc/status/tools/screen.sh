# runs in the VM as root: `tgos status` as a person sees it, with the installed measured.py (0.1.7) and with the changed one, on the same running system
new() { unshare -m bash -c 'mount --bind /var/lib/status-lab/new/measured.py /usr/lib/tgos/src/tgos/policy/measured.py && exec "$@"' new "$@"; }
echo "# VIRTUAL (lab VM, vTPM), $(. /etc/os-release; echo "$IMAGE_VERSION"), python3-cryptography $(rpm -q --qf '%{VERSION}' python3-cryptography)"
echo "# the certificate with the serial number 0 in the firmware's list of trusted certificates (mokutil --db):"
mokutil --db | grep -A4 -B4 "Serial Number: 0 " | grep -E "Serial Number|Subject:|Issuer:"; mokutil --db | grep -E "^ *Subject:" | sed "s/^ *//" | sort | uniq -c
for which in installed changed; do
  run=(tgos); [[ $which == changed ]] && run=(new tgos)
  echo; echo "## sudo tgos status, $which measured.py: sha256 $("${run[@]:0:${#run[@]}-1}" sha256sum /usr/lib/tgos/src/tgos/policy/measured.py | cut -c1-16)..., first 4 lines and the last one, screen and errors together"
  "${run[@]}" status >/run/status-lab.out 2>&1; rc=$?
  head -4 /run/status-lab.out | cut -c1-330; echo "..."; tail -1 /run/status-lab.out | cut -c1-200; echo "exit $rc, lines with CryptographyDeprecationWarning: $(grep -c CryptographyDeprecationWarning /run/status-lab.out)"
  "${run[@]}" status --json 2>/dev/null >/run/status-lab.$which.json
done
echo; echo "## every check says the same with both (tgos status --json):"
python3 -I - <<'P'
import json
a, b = (json.load(open(f"/run/status-lab.{w}.json")) for w in ("installed", "changed"))
print("verdicts:", a["verdict"]["state"], b["verdict"]["state"], "| checks:", len(a["checks"]), len(b["checks"]), "| checks with any difference:", [x["id"] for x, y in zip(a["checks"], b["checks"]) if x != y])
P
