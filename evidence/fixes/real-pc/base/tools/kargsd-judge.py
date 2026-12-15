"""What TGOS's own rules say to the boot lines that kargsd-harness.sh got from the real bootc: K-6 and the IOMMU list, and what is left of a line in the General entry.
Usage: kargsd-judge.py REPO LOG. The last two lines of the table are made up: the words twice, as they would stand there if bootc did not look what is there already."""
import collections
import re
import sys
from pathlib import Path

repo, log = Path(sys.argv[1]), Path(sys.argv[2]).read_text()
sys.path.insert(0, str(repo / "src"))
from tgos import bootentries as be                                                                                                # noqa: E402
from tgos.policy import cmdline                                                                                                   # noqa: E402

tokens = re.search(r"^   line: .*?(lockdown=integrity .*tgos\.mode=protected)", log, re.M)[1].split()
protected = be.ProtectedSet(tokens=tokens)
lines = []
for flow in log.split("##### flow ")[1:]:
    name = flow.split(";")[0].replace(", first line like ", " on a line like ")
    lines += [(f"{name}: {state}", text.strip()) for state, text in re.findall(r"^(installed: \S+|after bootc .*)\n   line: (.*)$", flow, re.M)]
whole = next(text for _, text in lines if "quiet" in text and "tgos.mode" in text)
lines += [("made up: twice", whole + " quiet rhgb"), ("made up: twice, other order", "quiet rhgb " + whole)]
bad = 0
print(f"{'flow: state':<72} {'quiet rhgb':<10} {'K-6':<9} {'IOMMU list':<10} General entry")
for name, text in lines:
    count = collections.Counter(text.split())
    cmd = cmdline.parse(text)
    if not cmd.protected:
        print(f"{name:<72} {count['quiet']} {count['rhgb']:<8} (not TGOS: no protected mode on this line)")
        continue
    k6, iommu = cmdline.dangerous_params(cmd), cmdline.iommu_allowlist_violations(cmd)
    general, removed = be.general_options(text, protected)
    kept = collections.Counter(general.split())
    right = sorted(removed) == sorted(tokens) and all(kept[w] == count[w] for w in ("quiet", "rhgb")) and general.endswith(" tgos.mode=general")
    bad += bool(k6 or iommu or not right)
    print(f"{name:<72} {count['quiet']} {count['rhgb']:<8} {'; '.join(k6) or 'nothing':<9} {'; '.join(iommu) or 'nothing':<10} "
          f"{'all ' + str(len(tokens)) + ' protected words gone, quiet ' + str(kept['quiet']) + 'x, rhgb ' + str(kept['rhgb']) + 'x' if right else 'WRONG: ' + general}")
print("RESULT:", "PASS" if not bad else "FAIL")
