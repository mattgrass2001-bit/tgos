#!/bin/bash
# Prover (round 4c, second proof): SHA-256 of every file of the shared tree that the round could touch (the repo is only read).
# usage (tgos-lab): bash tree_hashes.sh OUTFILE
cd /srv/tgos-lab/repo
find src tests data tools packaging image lab bench -type f ! -path '*/__pycache__/*' -print0 | sort -z | xargs -0 sha256sum > "$1"
wc -l < "$1"; sha256sum "$1" | cut -c1-16
