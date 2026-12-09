#!/bin/bash
# Skeptic diff4b-policy, run of 2026-12-07 22:15 onwards (the first skeptic run was interrupted at 19:35; its three leftover
# files were overwritten by this script). Copies the reviewer's scripts into this folder and re-runs them unmodified against the
# current tree and the pre-round-4b snapshot. p6b (own verifier with a memory limit) is run separately (s3_*).
set -u
R=/srv/tgos-lab/repo; HERE=$R/evidence/fixes/round4b/skeptic/diff4b-policy; REV=$R/evidence/fixes/round4b/review/diff4b-policy
PRE=/srv/tgos-lab/snap/pre-r4b-20261204
cd "$R" && sha256sum src/tgos/policy/*.py src/tgos/verifier/service.py src/tgos/status/collectors.py src/tgos/eventlog/*.py \
  src/tgos/evidence.py image/files/usr/libexec/tgos/tgos-protected-hardening lab/verifier-start.sh > "$HERE/tree-hashes-start.txt"
mkdir -p "$HERE/rerun" && cd "$HERE/rerun" || exit 1
for f in h.py p1_x86_words_not_counted.py p1b_amd_microcode_chain.py p1_kernel_proof.sh x86_words_in_vmlinux.py p2_honest_words.py \
         p3_amd_apu_74_pm2.py p3_amd_apu_hardening.sh p4_systemd_pull_not_counted.py p4_systemd_pull_generator.sh \
         p5_equivalents_not_counted.py p6_long_line_cpu.py p6b_one_request_oom.py; do cp "$REV/$f" .; done
run() { out=$1; tree=$2; shift 2; PYTHONPATH=$tree/src python3 -B "$@" > "$out" 2>&1; echo "$out rc=$?"; }
for s in p1_x86_words_not_counted p1b_amd_microcode_chain p2_honest_words p4_systemd_pull_not_counted p5_equivalents_not_counted; do
  run $s-current.txt $R $s.py & run $s-pre-r4b.txt $PRE $s.py & wait
done
bash p1_kernel_proof.sh > p1_kernel_proof.txt 2>&1; echo "p1_kernel_proof rc=$?"
python3 -B x86_words_in_vmlinux.py > x86_words_in_vmlinux.txt 2>&1; echo "x86_words rc=$?"
bash p3_amd_apu_hardening.sh "$PWD" > p3_amd_apu_hardening.txt 2>&1; echo "p3 hardening rc=$?"
run p3_amd_apu_74_pm2-current.txt $R p3_amd_apu_74_pm2.py
run p3_amd_apu_74_pm2-pre-r4b.txt $PRE p3_amd_apu_74_pm2.py
for w in 'systemd.pull=tar,sysext,verify=no,runtime=yes:x:http://192.0.2.1/x.tar' 'systemd.pull=tar,confext,verify=no:y:file:///var/tmp/y.tar'; do
  echo "############ $w"; bash p4_systemd_pull_generator.sh "$w"; done > p4_systemd_pull_generator.txt 2>&1; echo "p4 generator rc=$?"
rm -rf __pycache__
echo "== compared with the reviewer's outputs (no line = identical)"
cmp_() { diff -q "$1" "$REV/$2" >/dev/null && echo "identical: $1" || { echo "DIFFERS: $1 vs $2"; diff "$1" "$REV/$2" | head -${3:-12}; }; }
cmp_ p1_x86_words_not_counted-current.txt p1_x86_words_not_counted.txt
cmp_ p1b_amd_microcode_chain-current.txt p1b_amd_microcode_chain.txt
cmp_ p1_kernel_proof.txt p1_kernel_proof.txt
cmp_ x86_words_in_vmlinux.txt x86_words_in_vmlinux.txt
cmp_ p3_amd_apu_hardening.txt p3_amd_apu_hardening.txt
cmp_ p3_amd_apu_74_pm2-current.txt p3_amd_apu_74_pm2.txt
cmp_ p4_systemd_pull_not_counted-current.txt p4_systemd_pull_not_counted.txt
cmp_ p4_systemd_pull_generator.txt p4_systemd_pull_generator.txt
cmp_ p5_equivalents_not_counted-current.txt p5_equivalents_not_counted.txt
