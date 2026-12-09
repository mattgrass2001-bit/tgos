#!/bin/bash
# Build /srv/tgos-lab/r4-bootpath-b/tree-mine = the frozen pre-round-4 tree + ONLY the bootpath engineer's files from the
# live repo, so the unit suite measures the bootpath change alone (other engineers edit their files concurrently).
set -eu
SNAP=/srv/tgos-lab/snap/pre-r4-20261203
LIVE=/srv/tgos-lab/repo
T=/srv/tgos-lab/r4-bootpath-b/tree-mine
rm -rf "$T"; mkdir -p "$T"
for d in src tests data tools image lab packaging bench; do cp -r "$SNAP/$d" "$T/$d"; done
MINE="src/tgos/policy/measured.py src/tgos/policy/wellknown.py src/tgos/eventlog/tcg.py src/tgos/eventlog/uefi.py
      src/tgos/eventlog/ima.py tools/refvalues.py data/reference/shim-allowlist.json data/reference/grub-allowlist.json
      data/reference/README.md ${EXTRA_MINE:-}"
for f in $MINE; do cp "$LIVE/$f" "$T/$f"; done
rm -rf "$T/tests/vectors/fc45-mokmanager"; cp -r "$LIVE/tests/vectors/fc45-mokmanager" "$T/tests/vectors/"
for f in ${MINE_TESTS:-}; do cp "$LIVE/tests/$f" "$T/tests/$f"; done
find "$T" -name __pycache__ -prune -exec rm -rf {} +
echo "tree-mine: snapshot + $(echo $MINE | wc -w) bootpath files + fc45-mokmanager + tests: ${MINE_TESTS:-none}"
# tests: my new test file, and ONLY my FF3-3 edit of test_bootpath_anchor.py (the live file also carries the verdict
# engineer's PM-2 helper, which needs their files)
cp "$LIVE/tests/test_bootpath_r4.py" "$T/tests/"
python3 - "$T/tests/test_bootpath_anchor.py" <<'PY'
import sys
p = sys.argv[1]
s = open(p, encoding="utf-8").read()
old = '''                 "ima=off", "evm=fix", "initcall_blacklist=acpi_cpufreq_init", "driver_async_probe=nvme"]'''
new = '''                 "ima=off", "evm=fix", "initcall_blacklist=foo_driver_init", "initcall_blacklist=pci_iommu_init",
                 "initcall_blacklist=acpi_cpufreq_init,kexec_core_sysctl_init", "driver_async_probe=nvme"]'''
assert old in s
open(p, "w", encoding="utf-8").write(s.replace(old, new))
PY
cp "$LIVE/tests/fixtures/shim/fedora-45-shim-x64-16.1-7.mmx64.efi.gz" "$T/tests/fixtures/shim/"
echo "tree-mine tests: test_bootpath_r4.py + FF3-3 edit of test_bootpath_anchor.py + mmx64 fixture"
