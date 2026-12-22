#!/usr/bin/bash
# P-04 alone with candidate 4's code (eae9c50b), on tgos-dev reverted to candidate 2's snapshot m6-protected-0.1.9, against the lab verifier on
# 8080 as it runs now. Before the release run's step 2 needs tgos-dev.
export HOME=/root; set -u
REPO=/srv/tgos-lab/work/rel019c4-run-src; OUT=/srv/tgos-lab/work/p04-alone; cd $REPO
pgrep -f "^qemu-system-x86_64 -name tgos-tgos-dev," >/dev/null && { echo "!! tgos-dev runs"; exit 1; }
mkdir -p $OUT; echo "[$(date -u +%T)] verifier: $(curl -fs http://127.0.0.1:8080/v1/verifier | head -c 200)"
bash lab/vm-snapshot.sh tgos-dev revert m6-protected-0.1.9 2>&1 | tail -1
s=$(date +%s); bash lab/suite/run-suite.sh --target tgos-bootc --vm tgos-dev --only P-04 --out $OUT --revert-to m6-protected-0.1.9 >$OUT/suite.log 2>&1; echo "run-suite exit $? after $(( $(date +%s) - s )) s"
grep -E "P-04|RESULT|phase" $OUT/suite.log | cut -c1-240 | tail -12
python3 -I -c 'import json,sys; d=json.load(open(sys.argv[1])); [print(r.get("id"), r.get("outcome"), "|", json.dumps(r.get("observed"))[:600]) for r in d.get("results", d.get("tests", [])) if r.get("id")=="P-04"]' $OUT/security-report.json 2>&1 | head -5
pgrep -f "^qemu-system-x86_64 -name tgos-tgos-dev," >/dev/null && bash lab/vm-stop.sh tgos-dev 2>&1 | tail -1
echo "[$(date -u +%T)] verifier now: $(curl -fs http://127.0.0.1:8080/v1/verifier | head -c 120)"
echo "##### p04-alone done $(date -u +%T)"
