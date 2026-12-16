"""Apply one named planted fault to a copy of the repository (argv[1]) and exit."""
import sys
from pathlib import Path
repo, name = Path(sys.argv[1]), sys.argv[2]
BF = repo / "src/tgos/policy/bootfiles.py"
MS = repo / "src/tgos/policy/measured.py"
SV = repo / "src/tgos/verifier/service.py"
FAULTS = {
    "disk-only": (BF, "        other = next((a for a in args if grub_device(a) != device), None)\n",
                  "        other = next((a for a in args if grub_device(a).split(',')[0].rstrip(')') != "
                  "device.split(',')[0].rstrip(')')), None)\n"),
    "refuse-no-device": (BF, "        other = next((a for a in args if grub_device(a) != device), None)\n",
                         "        other = next((a for a in args if grub_device(a) != device or not device), None)\n"),
    "qn-from-first-quote": (SV, "        qn_matches = bool(qv.attest and hmac.compare_digest(qv.attest.qualified_signer, expected_qn))\n",
                            "        qn_matches = bool(qv.attest and hmac.compare_digest(qv.attest.qualified_signer, expected_qn)) and qv.ok\n"),
}
f, old, new = FAULTS[name]
t = f.read_text()
assert t.count(old) == 1, (name, t.count(old))
f.write_text(t.replace(old, new))
