#!/usr/bin/env bash
# The check against the real udev in a running lab VM: udev-compare.sh REPO VM EARLIER [SETS] (an earlier version of udev-check.py, to see that the comparison can fail)
REPO=${1:?}; VM=${2:?}; EARLIER=${3:?}; T=$(cd "$(dirname "$0")" && pwd)
s() { "$REPO/lab/vm-ssh.sh" "$VM" "$@"; }
s "sudo mkdir -p /root/fuzz"
for f in "$T/udev-fuzz.py:udev-fuzz.py" "$REPO/image/build/udev-check.py:udev-check.py" "$EARLIER:udev-check.earlier.py"; do s "sudo tee /root/fuzz/${f##*:} >/dev/null" <"${f%:*}"; done
echo "# $(date -u +%Y-%m-%dT%H:%M:%SZ) VIRTUAL: random udev rules, judged by image/build/udev-check.py and by the real udev (udevadm test) in the lab VM $VM"
echo "# 'MISSED' = the real udev opens the device or runs a program, and the check says nothing. The check may report more than udev does (maybe counts as yes)."
echo; echo "## udev-check.py of the work tree (sha256 $(sha256sum "$REPO/image/build/udev-check.py" | cut -c1-16))"
s "sudo python3 -B /root/fuzz/udev-fuzz.py /root/fuzz/udev-check.py ${4:-10000} 2"
echo; echo "## the script before its last correction (sha256 $(sha256sum "$EARLIER" | cut -c1-16)): can this comparison find a mistake?"
s "sudo python3 -B /root/fuzz/udev-fuzz.py /root/fuzz/udev-check.earlier.py 400 1"
