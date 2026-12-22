#!/usr/bin/env bash
# Runs a command on a PC that people use, with a hard limit for its memory, and behind their own programs for the processor and the disk (KI-326, D-281).
#
#   tools/capped.sh [MIB] COMMAND...      MIB: 200 to 4096, default 1024. No swap. At the limit the kernel ends the command, and nothing else.
#
# On 2026-12-22 a script on the owner's PC that was told in words to stay below 1 GB took 27 GB and froze his game. So the limit is the kernel's, not the script's.
# Without a limit that the kernel confirms, the command does not start. With more than 1024 MiB it does not start while a game runs either.
# A program that reads the journal gives its filter to journalctl (-u, -t, --since, -n) and reads line by line: a week of a PC's journal is many GB as JSON.
set -euo pipefail
die() { echo "capped.sh: $*" >&2; exit 125; }
mib=1024
if [[ "${1:-}" =~ ^[0-9]+$ ]]; then mib=$1; shift; fi
(( $# )) || { sed -n '2,8p' "$0" >&2; exit 2; }
(( mib >= 200 && mib <= 4096 )) || die "$mib MiB: from 200 to 4096 only"
if (( mib > 1024 )) && find "${CAPPED_CGROUP:-/sys/fs/cgroup}/user.slice" -type d -name 'app-steam-app*.scope' 2>/dev/null | grep -q .; then die "a game runs: at most 1024 MiB until it has ended"; fi
manager=--user; [[ $EUID -ne 0 ]] || manager=--system
command -v systemd-run >/dev/null || die "no systemd-run here, so no limit"
# The command starts only after the scope itself has read its limit back from the kernel.
exec systemd-run "$manager" --scope --collect --quiet -p "MemoryMax=${mib}M" -p MemorySwapMax=0 -p CPUWeight=20 -p IOWeight=20 -- \
  bash -c 'root=$1 want=$2; shift 2
    own=$(sed -n "s/^0:://p" /proc/self/cgroup); max=$(cat "$root$own/memory.max" 2>/dev/null) swap=$(cat "$root$own/memory.swap.max" 2>/dev/null)
    [[ $max == "$want" && $swap == 0 ]] || { echo "capped.sh: the kernel shows the limit ${max:-none}, not $want: the command does not start" >&2; exit 125; }
    exec nice -n 10 "$@"' capped "${CAPPED_CGROUP:-/sys/fs/cgroup}" $(( mib * 1048576 )) "$@"
