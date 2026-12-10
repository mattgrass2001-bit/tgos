#!/bin/bash
# Check 6f: what the project and the comparison's files say about the items of section 2 (read-only searches of the tree).
source "$(dirname "$0")/common.sh"
cd "$REPO"
echo "# $(date -u +%Y-%m-%dT%H:%M:%SZ), in $REPO"
B=evidence/M4/0.1.8/base
run grep -rnE 'uhid|71-logi|72-logitech|70-logitech|73-logitech|virtio_mmio|udev/rules|mddm|cmdline\.d|force_drivers|65-integration' \
  $B/README.md $B/diff.txt $B/identity.txt $B/logs $B/tools
run find image/files -path '*udev*'
run grep -n 'VERDICT_CHECKS =' src/tgos/policy/checks.py
run grep -rniE 'uhid|uinput' docs src image tests/system lab/suite research DEVELOPMENT.md --include=*.md --include=*.py --include=*.sh --include=*.just --include=*.json
run grep -n 'virtio' tests/fixtures/kernel/userspace-keys-tgos-0.1.1.tsv
