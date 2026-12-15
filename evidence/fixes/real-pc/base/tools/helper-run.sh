#!/usr/bin/env bash
# The project's test of the update helper (lab/image-helper-test.sh) with the trial image. First the files that the harness needs are read once: its test registry must answer
# within some 15 seconds, and on the lab's hard disk the first start of python3 alone took 11.
cd /work/tgos || exit 1
podman run --rm --network=none localhost/tgos:0.1.8-wip bash -c 'python3 -I -c "import http.server, json, os, re, sys, urllib.request, subprocess"; for p in skopeo bootc ostree rpm-ostree just jq podman; do $p --version; done' 2>&1 | grep -v "INFO Not"
exec bash lab/image-helper-test.sh localhost/tgos:0.1.8-wip --out /srv/tgos-lab/work/base/logs/helper-wip.txt
