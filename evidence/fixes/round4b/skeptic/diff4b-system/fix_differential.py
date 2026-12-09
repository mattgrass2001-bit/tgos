"""Skeptic (diff4b-system), S4B-1 step 9: does the complete candidate fix change any result for a measured line the kernel can really receive
(<= 2,047 bytes)? Random lines built from every parameter name and literal the policy code knows, on the genuine protected and the genuine
non-protected log, through the real measured.interpret() + evaluate(), once per tree.
  gen  FILE N                 (current tree) write N random lines
  eval FILE OUT               (either tree) every check's status, detail, remediation and data of every line, one JSON document per line
  cmp  A B                    compare two eval outputs
usage: PYTHONPATH=<tree>/src:<tree>/tests python3 -B fix_differential.py MODE ..."""
import json
import random
import sys
from collections import Counter

sys.dont_write_bytecode = True
mode = sys.argv[1]
if mode == "gen":
    from shape_sweep import names
    rnd = random.Random(20261207)
    pool = [n[2:] if n.startswith("V:") else n for n in names()]
    values = ["", "=off", "=on", "=0", "=1", "=2", "=off,on", "=on,off", "=on,igfx_off", "=pt,nopt", "=force_isolation", "=off,off", "=offline,off,igfx_off", "=auto,no_user_kernel", "=x"]
    iommu = ["intel_iommu", "amd_iommu", "iommu", "iommu.passthrough", "iommu.strict", "intremap", "initcall_blacklist=kexec_core_sysctl_init", "initcall-blacklist=x", "--unit", "-b"]
    lines = []
    while len(lines) < int(sys.argv[3]):
        words = []
        for _ in range(rnd.randint(1, 24)):
            w = rnd.choice(iommu if rnd.random() < 0.35 else pool)
            w = w if "=" in w else w + rnd.choice(values)
            words.append(w.replace("_", "-") if rnd.random() < 0.1 else w)
        line = " ".join(words)
        if len(line) < 1500:
            lines.append((rnd.choice(["tgos-dev-protected", "fc45-generic"]), line))
    json.dump(lines, open(sys.argv[2], "w"))
    print(f"{len(lines):,} random lines from {len(pool)} names and literals of the policy code; length {min(len(x) for _, x in lines)}-{max(len(x) for _, x in lines)} bytes")
elif mode == "eval":
    import test_bootpath_r4 as R4
    import test_ima_seal as S
    from tgos.eventlog import tcg
    from tgos.evidence import REQUIRED_BOUND_PCRS
    from tgos.policy import measured
    from tgos.policy.checks import EvalContext, RuntimeState, eac_v2_verdict, evaluate
    with open(sys.argv[3], "w") as out:
        for vm, line in json.load(open(sys.argv[2])):
            mb = measured.interpret(tcg.parse(R4.with_kargs(vm, line)), bound_pcrs=set(REQUIRED_BOUND_PCRS))
            assert mb.kernel_cmdline is not None and not any("keeps only" in m for m in mb.kernel_cmdline.malformed), line
            checks = evaluate(mb, RuntimeState(), S.WK, EvalContext(mode="remote", log_bound=True, boot_seal="ok"))
            out.write(json.dumps([vm, line, eac_v2_verdict(checks)["state"], {c.id: c.to_dict() for c in checks}], sort_keys=True) + "\n")
else:
    same = status = text = only_repeats = 0
    examples = []
    for a, b in zip(open(sys.argv[2]), open(sys.argv[3]), strict=True):
        if a == b:
            same += 1
            continue
        (vm, line, va, ca), (_, _, vb, cb) = json.loads(a), json.loads(b)
        bad = [i for i in ca if ca[i]["status"] != cb[i]["status"]]
        if va != vb or bad or ca.keys() != cb.keys():
            status += 1
            examples.append(("STATUS", vm, bad, line[:150]))
        else:
            text += 1
            ids = [i for i in ca if ca[i] != cb[i]]
            # expected: K-6 alone, and every finding it lost repeats, for another element of the SAME parameter, an effect it still reports
            before, after = (next((v["counted"] for v in c["K-6"].values() if isinstance(v, dict) and "counted" in v), []) for c in (ca, cb))
            effect = lambda f: (f.split(": element '", 1)[0], f.split("' ", 1)[-1])  # noqa: E731
            only_repeats += ids == ["K-6"] and Counter(after) <= Counter(before) and {effect(f) for f in before} == {effect(f) for f in after}
            if len([e for e in examples if e[0] == "text"]) < 3:
                i = ids[0]
                examples.append(("text", vm, ids, ca[i]["detail"][:230] + "   ->   " + cb[i]["detail"][:230]))
    print(f"identical in every check, status and text: {same:,}; same statuses and verdict, other wording: {text:,}; a different status or verdict: {status:,}")
    print(f"of the {text:,} with other wording, only K-6 differs and it only dropped repeats (another element of the same parameter with an effect it still reports): {only_repeats:,}")
    for e in sorted(examples)[:6]:
        print("  ", *e)
