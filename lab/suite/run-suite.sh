#!/usr/bin/env bash
# Run the TGOS M6 security validation suite (tests/system/securitysuite) inside the tgos-lab distro, as root.
#   wsl.exe -d tgos-lab -u root --exec bash lab/suite/run-suite.sh --target fedora-grubby --vm fc45-generic
#   ... --phases protected,general        run selected phases (boot configurations) only
#   ... --only N-07,N-10                  run selected tests (their phases are booted as needed)
#   ... --report-only                     rebuild evidence/M6/security-report.{json,md} from evidence/M6/results/
# A full run power-cycles the VM 11-12 times (~12 min of lab time): run it in the background and follow its log.
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
[[ $EUID -eq 0 ]] || { echo "run as root inside tgos-lab" >&2; exit 2; }
for c in qemu-system-x86_64 swtpm virt-fw-vars ssh socat python3; do
  command -v "$c" >/dev/null || { echo "missing $c" >&2; exit 2; }
done
export PYTHONPATH="$REPO/tests/system:$REPO/src${PYTHONPATH:+:$PYTHONPATH}"
export PYTHONDONTWRITEBYTECODE=1
exec python3 -m securitysuite "$@"
