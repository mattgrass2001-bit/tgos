#!/usr/bin/bash
# E-203: the guide's way out for 0.1.8 from the state E-202 reaches (lab/rpmostree-shutdown-test.sh --guide on the lab's 0.1.8 build).
export HOME=/root; set -u; cd /srv/tgos-lab/work/dev-checkout
echo "##### $(date -u +%T) checkout $(git rev-parse --short HEAD) plus lab/rpmostree-shutdown-test.sh ($(sha256sum lab/rpmostree-shutdown-test.sh | cut -c1-16))"
echo "localhost/tgos:0.1.8 $(podman image inspect localhost/tgos:0.1.8 --format '{{.Id}} {{ index .Labels "org.opencontainers.image.revision" }} {{ index .Labels "org.opencontainers.image.version" }}')"
bash lab/rpmostree-shutdown-test.sh --from m6-protected-0.1.8 --guide localhost/tgos:0.1.8; echo "##### e203 exit $?"
echo "##### e203 done $(date -u +%T)"
