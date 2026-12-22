#!/usr/bin/bash
# E-231 steps 8b and 9, addendum: PR 172's lab/record-deployments.sh and release_judge.py deployments (its worktree at cdcac1d) on a VM
# booted into the pin build: VM EVDIR. Starts the VM, records the VM's /tmp/tmp.* folders before and after (record-deployments copies
# its tool into a mktemp -d folder and removes it with a trap), runs the judge with --to the version the tool reports, stops the VM.
export HOME=/root; set +e; set -u
VM=$1; EV=$2; P=/srv/tgos-lab/work/pr172-src
cd $P && source lab/lib.sh && set +e && set -u
export LAB_MEM_RESERVE_MB=25395 LAB_VM_MIN_MB=6144
pgrep -f "^qemu-system-x86_64 -name tgos-" >/dev/null && { echo "!! a lab VM runs"; exit 1; }
echo "PR 172 worktree: $(git rev-parse HEAD)"
lab/vm-start.sh "$VM" --sb on --tpm on --iommu on --wait-ssh 600 2>&1 | tail -1
lab/vm-ssh.sh "$VM" 'timeout 300 systemctl is-system-running --wait; tr " " "\n" </proc/cmdline | grep -E "^(tgos.mode|ostree)="; t=$(tr " " "\n" </proc/cmdline | sed -n "s/^ostree=//p"); sudo sha256sum $(readlink -f /sysroot$t)/.ostree.cfs; echo "before: $(ls -d /tmp/tmp.* 2>/dev/null | wc -l) /tmp/tmp.* folders"' 2>&1 | tee $EV/deployments-before.txt
lab/record-deployments.sh "$VM" $EV/deployments.json; echo "record-deployments exit $?"
lab/vm-ssh.sh "$VM" 'echo "after: $(ls -d /tmp/tmp.* 2>/dev/null | wc -l) /tmp/tmp.* folders"; ls -d /tmp/tmp.* 2>/dev/null' 2>&1 | tee $EV/deployments-after.txt
V=$(python3 -I -c 'import json,re,sys; t=open(sys.argv[1]).read(); s=re.search(r"^\[",t,re.M); d=json.JSONDecoder().raw_decode(t[s.start():])[0]; b=[x for x in d if x.get("booted")]; print((b or d)[0].get("tgos_version",""))' $EV/deployments.json 2>/dev/null)
echo "the booted deployment's tgos_version: '$V'"
python3 -I lab/release_judge.py deployments --to "${V:-0.1.8}" $EV/deployments.json 2>&1 | tee $EV/release-judge-deployments.txt; echo "release_judge exit ${PIPESTATUS[0]}" | tee -a $EV/release-judge-deployments.txt
lab/vm-stop.sh "$VM" 2>&1 | tail -1
