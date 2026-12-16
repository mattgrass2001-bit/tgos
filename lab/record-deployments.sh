#!/usr/bin/env bash
# Read the deployments of a running lab VM with tools/deployments.py read (E-259) and keep the tool's JSON (E-284).
#
#   lab/record-deployments.sh VM FILE
#
# K-11 (D-115) passes only for a .ostree.cfs digest listed in data/reference/deployments.json, and a release cannot list its
# own ("Publishing a version", step 4, in docs/build-and-test.md). So the release run reads the digests on its VMs:
# lab/release-test.sh after the update and after the switch to the NVIDIA image, lab/image-install-test.sh on the fresh
# installation. lab/release_judge.py deployments judges the files. The tool goes to the VM as a copy in a new private
# directory and runs as `sudo python3 -I` (its `read` needs only Python's standard library). FILE gets the JSON, FILE.err
# what the tool printed on stderr (removed when empty). Exit status: the read's (1 when a deployment has no readable
# composefs image), or ssh's.
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
VM="${1:?usage: lab/record-deployments.sh VM FILE}"
FILE="${2:?usage: lab/record-deployments.sh VM FILE}"
mkdir -p "$(dirname "$FILE")"
rc=0
"$REPO/lab/vm-ssh.sh" "$VM" 'd=$(mktemp -d) || exit 1; trap "rm -rf -- \"\$d\"" EXIT; cat >"$d/deployments.py" && sudo python3 -I "$d/deployments.py" read' \
  <"$REPO/tools/deployments.py" >"$FILE" 2>"$FILE.err" || rc=$?
[[ -s "$FILE.err" ]] || rm -f "$FILE.err"
python3 -I - "$FILE" "$VM" "$rc" <<'PY' || true      # a summary only: the exit status stays the read's
import json, re, sys
path, vm, rc = sys.argv[1:4]
text = open(path, encoding="utf-8", errors="replace").read()
try:
    start = re.search(r"^\[", text, re.M)
    found = json.JSONDecoder().raw_decode(text[start.start() if start else len(text):])[0]
except ValueError as e:
    print(f"deployments of {vm}: no JSON list in {path} ({e}), exit {rc}")
    sys.exit(0)
print(f"deployments of {vm} ({path}), exit {rc}:")
for d in found if isinstance(found, list) else []:
    if isinstance(d, dict):
        print(f"  {'booted' if d.get('booted') is True else '      '} {d.get('image')} {d.get('tgos_version')} build id "
              f"{d.get('build_id')} cfs_sha256 {d.get('cfs_sha256')} {d.get('problem') or ''}".rstrip())
PY
exit "$rc"
