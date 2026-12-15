"""Replay the IMA log of a test run (the '--- full IMA log' section) into a SHA-1 PCR 10 and compare it with the
TPM's PCR 10 that the run printed. IMA's ascii log gives each entry's template hash; PCR 10 = SHA1(PCR || hash), from 20 zero bytes."""
import hashlib, re, sys
text = open(sys.argv[1], encoding="utf-8", errors="replace").read()
log = text.split("--- full IMA log", 1)[1].split("pcr10-sha1:", 1)[0]
tpm = re.search(r"pcr10-sha1: ([0-9A-Fa-f]{40})", text).group(1).lower()
pcr = bytes(20); n = 0; iommu = 0
for line in log.splitlines():
    f = line.split()
    if len(f) >= 4 and f[0] == "10":
        pcr = hashlib.sha1(pcr + bytes.fromhex(f[1])).digest(); n += 1
        iommu += f[4].startswith("iommu-state") if len(f) > 4 else 0
print(f"entries replayed: {n} (iommu records: {iommu})")
print(f"replayed PCR 10: {pcr.hex()}")
print(f"TPM's PCR 10:    {tpm}")
print("MATCH" if pcr.hex() == tpm else "DIFFERENT")
