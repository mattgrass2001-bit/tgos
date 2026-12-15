#!/usr/bin/bash
# E-202: lab/rpmostree-shutdown-test.sh, first on the lab's build of 0.1.8, then on localhost/tgos:dev (dev ca69862, with D-089's fix).
export HOME=/root; set -u; cd /srv/tgos-lab/work/dev-checkout
echo "##### $(date -u +%T) checkout $(git rev-parse --short HEAD) plus lab/rpmostree-shutdown-test.sh ($(sha256sum lab/rpmostree-shutdown-test.sh | cut -c1-16))"
for t in 0.1.8 dev; do echo "localhost/tgos:$t $(podman image inspect localhost/tgos:$t --format '{{.Id}} {{ index .Labels "org.opencontainers.image.revision" }} {{ index .Labels "org.opencontainers.image.version" }} {{.Created.UTC}}')"; done
echo "##### $(date -u +%T) on localhost/tgos:0.1.8"
bash lab/rpmostree-shutdown-test.sh --from m6-protected-0.1.8 localhost/tgos:0.1.8; echo "##### e202 0.1.8 exit $?"
echo "##### $(date -u +%T) on localhost/tgos:dev"
bash lab/rpmostree-shutdown-test.sh --from m6-protected-0.1.8 localhost/tgos:dev; echo "##### e202 dev exit $?"
echo "##### e202 done $(date -u +%T)"
