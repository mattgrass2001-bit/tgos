"""python3 c_cmp.py NEW OLD: the two outputs of c_fuzz.py, run by run."""
import collections, json, sys
RANK = {"fail": 0, "unknown": 1, "warn": 2, "n/a": 2, "pass": 3}
S = ("K-2", "K-3", "K-4", "K-5", "IO-1", "IO-2"); VR = {"not_met": 0, "met_on_virtual_tpm": 1, "met": 2}
c = collections.Counter(); ex = {}
def hit(k, a, more=""):
    c[k] += 1; ex.setdefault(k, (a["n"], more, a["in"]))
for la, lb in zip(open(sys.argv[1]), open(sys.argv[2])):
    a, b = json.loads(la), json.loads(lb); c["runs"] += 1
    if "error" in a or "error" in b: c["error"] += 1; ex.setdefault("error", (a.get("error"), b.get("error"))); continue
    assert a["in"] == b["in"]
    A, B = {x["id"]: x for x in a["checks"]}, {x["id"]: x for x in b["checks"]}
    assert [x["id"] for x in a["checks"]] == [x["id"] for x in b["checks"]]
    c["met new " + a["v"]["state"]] += 1; c["met old " + b["v"]["state"]] += 1
    if VR[a["v"]["state"]] > VR[b["v"]["state"]]: hit("VERDICT BETTER", a)
    if VR[a["v"]["state"]] < VR[b["v"]["state"]]: c["verdict worse"] += 1
    req = A["K-13"]["evidence"].get("requirements")
    for i in A:
        x, y = A[i], B[i]
        if i not in S + ("K-13",) and x != y: hit("another check differs " + i, a)
        if i == "K-13":
            if (x["status"], x["basis"]) != (y["status"], y["basis"]): hit("K-13 status differs", a)
            continue
        if i not in S: continue
        if RANK[x["status"]] > RANK[y["status"]]: hit("STATUS BETTER " + i, a)
        if req is None and x != y: hit("differs although K-13 read nothing", a, i)
        if req is None: continue
        r = req[i][0]
        if x["status"] == "pass" and r == "fail": hit("pass although contradicted", a, i)
        if x["basis"] != y["basis"] and x["basis"] == "measured" and x["status"] == "pass" and r != "pass": hit("measured without the state", a, i)
        if x["status"] == "fail" and y["status"] != "fail":
            c["new failure"] += 1
            if A["K-13"]["status"] == "unknown" and "UNVERIFIED" in A["K-13"]["detail"]: hit("new failure from a K-13 that is UNVERIFIED", a, i)
            if y["status"] == "unknown" and "UNVERIFIED" in y["detail"]: hit("UNVERIFIED became a measured failure", a, i)
            if "K-10" in A and A["K-10"]["status"] != "pass": hit("new failure although K-10 does not pass in the end", a, i)
            if y["status"] == "pass" and A["IO-1"]["evidence"].get("handheld") and i == "IO-1": hit("exempt handheld fails", a)
        if x["status"] != "pass" and "the pass does not rest" in x["detail"]: hit("'the pass' in the text of a check that is " + x["status"], a, i)
        if i == "IO-1" and r == "fail" and "no TPM measurement" in x["detail"]: hit("IO-1 fails by the measurement and says none exists", a)
        if i == "IO-1" and x["status"] == "fail" and x["basis"] == "measured" and "measured by the initrd" in x["detail"] and x["evidence"]["hardware_state_basis"] != "measured": hit("IO-1 fails by the measurement, hardware_state_basis is not measured", a)
        if i == "K-3" and x["status"] == "pass" and "lockdown=confidentiality" in str(A["K-13"]["evidence"].get("word")): hit("K-3 passes on measured confidentiality", a)
        if i == "K-5" and x["status"] == "pass" and r == "pass" and "proves the request only" in x["detail"] and x["basis"] == "measured": hit("K-5 passes measured and says only the request is proven", a)
        if x["status"] == "fail" and x["basis"] == "runtime" and r == "fail": hit("contradicted by the measurement, basis stays runtime", a, i)
        if x["status"] == "unknown" and r == "pass" and "UNVERIFIED" not in x["detail"]: hit("unknown although the state was shown (by design)", a, i)
for k, n in sorted(c.items()): print(f"{n:6} {k}")
print()
for k, v in ex.items(): print(k, "|", json.dumps(v)[:700])
