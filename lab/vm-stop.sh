#!/usr/bin/env bash
# Stop a lab VM: ACPI power-down via QMP, then force after a timeout (or immediately with --force).
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
NAME="${1:?usage: vm-stop.sh NAME [--force] [--timeout SECS]}"; shift
FORCE=0; TIMEOUT=120
while [[ $# -gt 0 ]]; do
  case "$1" in --force) FORCE=1; shift ;; --timeout) TIMEOUT="$2"; shift 2 ;; *) die "unknown option $1" ;; esac
done
load_vm "$NAME"
if vm_running; then
  pid="$(cat "$RUN_DIR/qemu.pid")"
  if [[ "$FORCE" == 0 ]]; then
    qmp '{"execute":"system_powerdown"}' >/dev/null || true
    for ((i = 0; i < TIMEOUT; i++)); do kill -0 "$pid" 2>/dev/null || break; sleep 1; done
  fi
  if kill -0 "$pid" 2>/dev/null; then
    log "forcing $NAME off"
    qmp '{"execute":"quit"}' >/dev/null 2>&1 || kill "$pid" 2>/dev/null || true
    sleep 1; kill -9 "$pid" 2>/dev/null || true
  fi
fi
if [[ -f "$RUN_DIR/swtpm.pid" ]]; then kill "$(cat "$RUN_DIR/swtpm.pid")" 2>/dev/null || true; fi
rm -f "$RUN_DIR"/*.pid "$RUN_DIR"/*.sock
printf '%s\n' "$(date -Is) stop" >>"$LOG_DIR/boots.log"
log "$NAME stopped"
