"""Print the 'iommu' IMA critical-data records of a test log as text: PCR, event name, and the decoded buffer.
Reads the log up to its '--- full IMA log' section, so that each record is printed once."""
import re, sys
text = open(sys.argv[1], encoding="utf-8", errors="replace").read().split("--- full IMA log", 1)[0]
for line in text.splitlines():
    m = re.match(r"^(\d+) ([0-9a-f]{40}) ima-buf (\S+) (iommu-state\S*) ([0-9a-f]+)$", line.strip())
    if m:
        print(f"--- PCR {m.group(1)}, event {m.group(4)}, data digest {m.group(3)}")
        print(bytes.fromhex(m.group(5)).decode("ascii", "replace"), end="")
