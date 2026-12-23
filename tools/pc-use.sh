# What a PC that people use is doing now: read by tools/capped.sh and lab/host-container.sh, which stay out of the way (KI-326, D-281). Sourced, not run. Needs no root.
PC_CGROUP="${PC_CGROUP:-/sys/fs/cgroup}"

# One line for each game: Steam gives every game a control group of its own; games of other launchers are found by Wine's or Proton's server. Nothing: no game.
pc_games() { { find "$PC_CGROUP/user.slice" -type d -name 'app-steam-app*.scope' 2>/dev/null; pgrep -a -x wineserver; } || true; }

# The MiB that the lab's running container may use; nothing without one. podman's helper conmon has the container's id in its command line.
pc_lab_mib() {
  local id max
  id=$(pgrep -a -x conmon | sed -nE 's/^.* -c ([0-9a-f]{64}) .* -n '"${1:-tgos-lab}"'( .*)?$/\1/p' | sed -n 1p) || true
  [[ -n "$id" ]] || return 0
  max=$(cat "$PC_CGROUP/machine.slice/libpod-$id.scope/memory.max" 2>/dev/null) || true
  if [[ "$max" =~ ^[0-9]+$ ]]; then echo $(( max / 1048576 )); else echo 8192; fi         # no limit to be read: as if it had all that the project may use
}

# The MiB that the commands of tools/capped.sh which run now may use together, root's and the users'.
pc_commands_mib() {
  local sum=0 scope max
  for scope in "$PC_CGROUP"/tgoswork.slice/*.scope "$PC_CGROUP"/user.slice/user-*.slice/user@*.service/tgoswork.slice/*.scope; do
    grep -qs '^populated 1' "$scope/cgroup.events" || continue
    max=$(cat "$scope/memory.max" 2>/dev/null) || true
    if [[ "$max" =~ ^[0-9]+$ ]]; then sum=$(( sum + max / 1048576 )); else sum=$(( sum + 8192 )); fi
  done
  echo "$sum"
}
