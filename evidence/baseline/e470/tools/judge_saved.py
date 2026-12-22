"""Judge saved signed results against TGOS baseline 1 offline (E-470): which criteria a recorded start meets. It reads only
each check's id, status and basis; it does not check the signature (the records name the verifiers that signed them).
Run from the repository's root: PYTHONPATH=src python3 evidence/baseline/e470/tools/judge_saved.py FILE..."""
import json
import sys

from tgos.policy import baseline

for name in sys.argv[1:]:
    with open(name, encoding="utf-8") as f:
        data = json.load(f)
    result = data.get("result", data)
    v = baseline.judge(result.get("checks"))
    trust = (result.get("verdicts") or {}).get("hardware_trust")
    eac = ((result.get("verdicts") or {}).get("eac_linux_v2_platform_requirements") or {}).get("state")
    print(f"{name}: baseline 1 {v['state']}; verdict {eac}; hardware_trust {trust}")
    for reason in v["reasons"]:
        print(f"  {reason}")
