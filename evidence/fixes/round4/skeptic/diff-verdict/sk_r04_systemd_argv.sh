#!/usr/bin/bash
# Skeptic (diff-verdict DV-R04): how the TGOS image's OWN systemd binary parses the init-argv words the kernel would
# hand PID 1. Read-only: podman run --rm --pull=never --network=none on localhost/tgos:dev2 (nothing built/pulled/tagged).
# systemd runs as a CHILD of sh (not PID 1), so a parse error is reported instead of silently ending option parsing;
# '--version' makes it print and exit right after parsing. (As PID 1 an unknown option only ends option parsing, and an
# invalid VALUE of a known option makes PID 1 fail: "Failed to parse command line arguments" -> freeze.)
set -uo pipefail
IMG=localhost/tgos:dev2
echo "image: $IMG ($(podman image inspect --format '{{.Id}}' $IMG | cut -c1-12))"
timeout 300 podman run --rm --pull=never --network=none "$IMG" sh -c '
rpm -q systemd dracut
S=/usr/lib/systemd/systemd
try() { printf "%-48s" "argv: $*"; out=$("$S" "$@" --version 2>&1 | head -1); echo " rc=$? -> ${out:0:110}"; }
try --confirm-spawn
try --confirm
try --crash-shell
try --crash-sh
try --crash-action shell
try --crash-action reboot
try --crash-action freeze
try --unit x
try --un rescue.target
try --dump-core
try --show-status
try --service-watchdogs 0
try -s
try -b
try --bogus-option
echo "--- a positional word (rhgb, as the Bazzite kargs hand init) BEFORE the option: is parsing continued?"
try rhgb --crash-action shell
try rhgb splash --crash-action shell
echo "--- systemd --help (option list as shipped)"
"$S" --help 2>&1 | grep -E "^ +--(unit|crash|confirm|dump-core|show-status|log|default-std|machine-id|service-watch)" | head -20
true'
