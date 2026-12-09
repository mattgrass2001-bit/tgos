#!/bin/bash
# Final review: tests that cannot fail for the reason they state.
export PYTHONDONTWRITEBYTECODE=1; W=$(mktemp -d /tmp/fr-weak.XXXX); trap 'rm -rf "$W"' EXIT
cp -r /srv/tgos-lab/repo/{src,tests,data,image,tools,docs} "$W/"; cd "$W"
echo "== 1. kargs_delete_command() and measured.py without any quoting: test_the_remediation_command_can_be_pasted"
sed -i 's/--delete=" + shlex.quote(token)/--delete=" + token/' src/tgos/policy/cmdline.py; grep -n '"sudo rpm-ostree kargs --delete=" + token' src/tgos/policy/cmdline.py
PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/test_param_effects.py -k can_be_pasted 2>&1 | tail -3
PYTHONPATH=src:tests python3 - <<'P'
import re, subprocess, test_cmdline_semantics as cs
t = cs.appraise(cs.STOCK_ARGV + cs.PROTECTED + ["mem=4G$(echo${IFS}INJECTED>&2)"])[1]["K-6"].remediation
cmd = t.split("boot entry: ")[1].split(", then")[0]; r = subprocess.run(["bash", "-c", "sudo(){ :; }; " + cmd], capture_output=True, text=True)
print("unquoted command in a real bash:", cmd, "->", r.stderr.strip())
P
cp /srv/tgos-lab/repo/src/tgos/policy/cmdline.py src/tgos/policy/
echo "== 2. the trace_instance rule removed: test_trace_instance_hidden_behind_a_tab_counts"
sed -i 's/k == "trace_instance" and/k == "trace_instanceX" and/' src/tgos/policy/cmdline.py; grep -c trace_instanceX src/tgos/policy/cmdline.py
PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/test_param_effects.py -k hidden_behind_a_tab 2>&1 | tail -3
cp /srv/tgos-lab/repo/src/tgos/policy/cmdline.py src/tgos/policy/
echo "== 3. measured.py's command (MB-2) unquoted: every test file that mentions kargs or remediation"
sed -i 's/`{kcmd.kargs_delete_command(t)}`/`sudo rpm-ostree kargs --delete={t}`/' src/tgos/policy/measured.py; grep -c 'delete={t}`' src/tgos/policy/measured.py
F=$(grep -lE "kargs|remediation" tests/test_*.py); echo $F
PYTHONPATH=src timeout 500 python3 -m pytest -q -p no:cacheprovider $F 2>&1 | grep -E "^FAILED|passed|failed" | cut -c1-200 > mut.txt
cp /srv/tgos-lab/repo/src/tgos/policy/measured.py src/tgos/policy/
PYTHONPATH=src timeout 500 python3 -m pytest -q -p no:cacheprovider $F 2>&1 | grep -E "^FAILED|passed|failed" | cut -c1-200 > base.txt
echo "mutated: $(tail -1 mut.txt)"; echo "original (same scratch copy): $(tail -1 base.txt)"; echo "only with the mutation:"; grep ^FAILED mut.txt | grep -vxFf <(grep ^FAILED base.txt)
