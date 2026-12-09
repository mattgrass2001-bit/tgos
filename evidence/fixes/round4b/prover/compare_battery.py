"""Prover (round 4b): compare the round-2 battery's outputs on the current tree with the round-4 prover's (code = pre-round-4b snapshot).
For every output file: the sequence of verdict states and check statuses in it, and whether any of them became less strict.
usage (tgos-lab): python3 -B compare_battery.py"""
import re
from pathlib import Path

OLD, NEW = Path("/srv/tgos-lab/prover4/prove-rerun/out"), Path("/srv/tgos-lab/prover4b/prove-rerun/out")
STATE = re.compile(r"\b(met_on_virtual_tpm|not_met|(?<![_\w])met(?![_\w]))\b")
CHECK = re.compile(r"\b((?:TPM|MB|SB|K|IO|PM|VIRT|CPU)-\d+)\b\W{0,6}(pass|fail|warn|unknown|n/a)\b", re.I)
NORM = [(re.compile(p), r) for p, r in ((r"20\d\d-\d\d-\d\dT[\d:.]+Z", "T"), (r"[0-9a-f]{16,}", "H"), (r"/tmp/\S+", "/tmp/X"), (r"\b\d+\.\d+ ?s\b", "N s"),
                                        (r"\b17\d{8}\b", "EPOCH"), (r"pid \d+", "pid N"), (r"127\.0\.0\.1:\d+", "ADDR"), (r"port \d+", "port N"))]


def norm(text):
    for p, r in NORM:
        text = p.sub(r, text)
    return text


names = sorted({p.name for p in OLD.glob("*.txt")} | {p.name for p in NEW.glob("*.txt")})
same = changed = 0
worse = []
for n in names:
    if not (OLD / n).exists() or not (NEW / n).exists():
        print(f"ONLY IN {'OLD' if (OLD / n).exists() else 'NEW'}: {n}")
        continue
    a, b = norm((OLD / n).read_text(errors="replace")), norm((NEW / n).read_text(errors="replace"))
    if a == b:
        same += 1
        continue
    sa, sb = STATE.findall(a), STATE.findall(b)
    ca, cb = CHECK.findall(a), CHECK.findall(b)
    ea, eb = re.findall(r"# exit code: (\d+)", a), re.findall(r"# exit code: (\d+)", b)
    flips = [i for i, (x, y) in enumerate(zip(sa, sb)) if x != y]
    changed += 1
    print(f"{n[:90]:90} verdict words {len(sa)}/{len(sb)} {'identical' if sa == sb else 'DIFFERENT at ' + str(flips[:5])}; check statuses "
          f"{'identical' if ca == cb else 'different: ' + str([(x, y) for x, y in zip(ca, cb) if x != y][:4])}; exit {ea}->{eb}")
    for i in flips:
        if sa[i] == "not_met" and sb[i] != "not_met":
            worse.append((n, i))
print(f"# {len(names)} outputs: {same} identical after normalising times, hashes and ports, {changed} with text differences (listed above)")
print(f"# a verdict word that was not_met and is now met: {worse or 'none'}")
