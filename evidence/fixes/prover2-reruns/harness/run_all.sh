#!/usr/bin/env bash
# Runs every live phase in order; each phase's transcript goes to evidence/fixes/prover2-live-*.txt
P=/mnt/c/Users/user/AppData/Local/Temp/claude/5d91b9c1173169cc/2a31d1c1-94ff-41b1-8676-eade562ebfc7/scratchpad/prove/live
EV=/mnt/c/Users/user/AppData/Roaming/Claude/scratch-workspaces/a04c04b0-108a-4edf-9fb0-fbfb817b1c47/9c46e2ad-186c-4051-a3df-c72911d63ff9/scratch-2026-12-01-ca6569/evidence/fixes
hdr() { echo "# Independent prover re-run (2026-12-03): live attacks against the current TGOS verifier code."
        echo "# Driver: live.sh $1 (scratchpad prove/live). VIRTUAL hardware only: OVMF + swtpm vTPM under KVM in WSL2."; }
{ hdr phase0; bash "$P/live.sh" phase0; } 2>&1 | tee "$EV/prover2-live-0-verifier.txt"
{ hdr grub; bash "$P/live.sh" grub; } 2>&1 | tee "$EV/prover2-live-1-grub-append.txt"
{ hdr protected; bash "$P/live.sh" protected; } 2>&1 | tee "$EV/prover2-live-2-grub-protected.txt"
{ hdr cleanup; bash "$P/live.sh" cleanup; } 2>&1 | tee -a "$EV/prover2-live-2-grub-protected.txt"
{ hdr uki; bash "$P/live.sh" uki; } 2>&1 | tee "$EV/prover2-live-3-uki-fc45.txt"
echo ALL-PHASES-DONE
