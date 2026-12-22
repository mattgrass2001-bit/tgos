#!/usr/bin/env bash
# Runs a command on a PC that people use, with a hard limit for its memory, and behind their own programs for the processor and the disk (KI-326, D-281).
#
#   tools/capped.sh [MIB] COMMAND...      MIB: 200 to 4096, default 1024. No swap. At the limit the kernel ends the command, and nothing else.
#   sudo tools/capped.sh ...              the same for a command that needs root. Not the other way round: sudo, podman and flatpak start their program outside the limit.
#
# On 2026-12-22 a script on the owner's PC that was told in words to stay below 1 GB took 27 GB and froze a game. So the limit is the kernel's, not the script's.
# All commands that run this way share one group (tgoswork.slice), which may use what the project's 8192 MiB leave beside the lab, and 1024 MiB while a game runs.
# Without a limit that the kernel confirms, the command does not start.
# A program that reads the journal gives its filter to journalctl (-u, -t, --since, -n) and reads line by line: a week of a PC's journal is many GB as JSON.
set -euo pipefail
die() { echo "capped.sh: $*" >&2; exit 125; }
. "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/pc-use.sh"
capped_mib=1024
if [[ "${1:-}" =~ ^[0-9]+$ ]]; then capped_mib=$1; shift; fi
(( $# )) || { sed -n '2,10p' "$0" >&2; exit 2; }
(( capped_mib >= 200 && capped_mib <= 4096 )) || die "$capped_mib MiB: from 200 to 4096 only"
case "${1##*/}" in sudo | run0 | su | pkexec | podman | docker | flatpak | systemd-run | toolbox | distrobox) die "$1 starts its program outside this limit (for root: sudo tools/capped.sh ...)" ;; esac

# What all of these commands together may use now.
capped_all=8192; capped_why="the project's share of this PC"
capped_lab=$(pc_lab_mib); [[ -z "$capped_lab" ]] || { capped_all=$(( capped_all - capped_lab )); capped_why="the lab runs, with $capped_lab MiB"; }
if [[ -n "$(pc_games)" ]] && (( capped_all > 1024 )); then capped_all=1024; capped_why="a game runs"; fi
if [[ $EUID -eq 0 ]]; then capped_to=--system; capped_other=("$PC_CGROUP"/user.slice/user-*.slice/user@*.service/tgoswork.slice); else capped_to=--user; capped_other=("$PC_CGROUP/tgoswork.slice"); fi
for capped_dir in "${capped_other[@]}"; do             # the same group of the other side (root's, or the users') while something runs in it
  grep -qs '^populated 1' "$capped_dir/cgroup.events" || continue
  capped_all=$(( capped_all - $(cat "$capped_dir/memory.max") / 1048576 )); capped_why+=", and other commands of ours run in ${capped_dir#"$PC_CGROUP"/}"
done
(( capped_mib <= capped_all )) || die "$capped_mib MiB are too much now: $(( capped_all > 0 ? capped_all : 0 )) are left ($capped_why)"

command -v systemd-run >/dev/null || die "no systemd-run here, so no limit"
systemctl "$capped_to" set-property --runtime tgoswork.slice "MemoryMax=${capped_all}M" MemorySwapMax=0 CPUWeight=20 IOWeight=20 || die "systemd set no limit"
# --expand-environment=no: systemd-run would replace $words of the command. The command starts only after the scope itself has read both limits back from the kernel.
exec systemd-run "$capped_to" --scope --collect --quiet --expand-environment=no --slice=tgoswork.slice -p "MemoryMax=${capped_mib}M" -p MemorySwapMax=0 -- \
  bash -c 'capped_own=$1$(sed -n "s/^0:://p" /proc/self/cgroup)
    capped_is="$(cat "$capped_own/memory.max" "$capped_own/memory.swap.max" "$capped_own/../memory.max" "$capped_own/../memory.swap.max" 2>/dev/null | tr "\n" " ")"
    [[ "$capped_own" == */tgoswork.slice/*.scope && "$capped_is" == "$2 0 $3 0 " ]] || { echo "capped.sh: the kernel shows the limits \"$capped_is\", not $2 of $3: the command does not start" >&2; exit 125; }
    shift 3; echo 1000 >/proc/self/oom_score_adj; exec nice -n 10 "$@"' capped "$PC_CGROUP" $(( capped_mib * 1048576 )) $(( capped_all * 1048576 )) "$@"
