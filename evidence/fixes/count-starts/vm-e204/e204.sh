#!/usr/bin/bash
# E-204: lab/count-starts-test.sh on localhost/tgos:dev built from dev bca03ec (PR 113, E-224).
export HOME=/root; set -u; cd /srv/tgos-lab/work/dev-checkout
echo "##### $(date -u +%T) checkout $(git rev-parse --short HEAD) plus lab/count-starts-test.sh ($(sha256sum lab/count-starts-test.sh | cut -c1-16))"
echo "localhost/tgos:dev $(podman image inspect localhost/tgos:dev --format '{{.Id}} {{ index .Labels "org.opencontainers.image.revision" }} {{ index .Labels "org.opencontainers.image.version" }}')"
bash lab/count-starts-test.sh --from m6-protected-0.1.8 localhost/tgos:dev; echo "##### e204 exit $?"
echo "##### e204 done $(date -u +%T)"
