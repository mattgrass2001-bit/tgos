#!/bin/bash
# Read-only: greenboot and the bootupd static GRUB snippets that ff_grubvariants.py exercises (localhost/tgos:dev2),
# and where the local appraiser reads the GRUB allowlist from (the deployment's /usr copy).
# Run as root inside tgos-lab:  cd <repo> && bash evidence/fixes/round3/review/falsefail/grub_static_facts.sh
set -u
echo "== $(date -u)"
podman run --rm --pull=never --network=none localhost/tgos:dev2 bash -c '
  rpm -q greenboot greenboot-default-health-checks
  ls /usr/lib/bootupd/grub2-static/configs.d/
  echo "## 08_greenboot.cfg"; grep -v "^\s*#" /usr/lib/bootupd/grub2-static/configs.d/08_greenboot.cfg
  echo "## 14_menu_show_once.cfg"; grep -v "^\s*#" /usr/lib/bootupd/grub2-static/configs.d/14_menu_show_once.cfg
  echo "## GRUB allowlist the image (and so each deployment) carries:"; ls -l /usr/lib/tgos/data/reference/grub-allowlist.json
  python3 -c "import json; d=json.load(open(\"/usr/lib/tgos/data/reference/grub-allowlist.json\")); [print(\" \", e[\"version\"], e[\"authenticode_sha256\"][:16]) for e in d[\"entries\"]]"'
echo "## local appraiser (tgos status) loads the default WellKnownKeys -> sibling/default grub-allowlist.json:"
grep -n "WellKnownKeys.load()" src/tgos/cli.py | head -2
grep -n "^DEFAULT_GRUB_ALLOWLIST" src/tgos/policy/measured.py
