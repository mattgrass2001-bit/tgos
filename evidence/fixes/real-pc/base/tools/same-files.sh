#!/usr/bin/env bash
# Are the files of this section in a trial image those of the work tree? And what else of TGOS has changed in the tree since? same-files.sh REPO IMAGE
REPO=${1:?}; IMAGE=${2:?}
echo "## $IMAGE ($(podman image inspect "$IMAGE" --format '{{.Id}}' 2>/dev/null | cut -c1-12)) against the work tree at $(date -u +%H:%M) UTC"
podman run --rm --network=none -v "$REPO:/repo:ro" "$IMAGE" bash -c 'cd /repo/image/files
  for f in usr/share/ublue-os/just/60-custom.just usr/lib/udev/rules.d/71-logi-ffb-uhid.rules; do cmp "/$f" "$f" && echo "the same: /$f"; done
  cmp -s /usr/share/doc/tgos/image-README.md /repo/image/README.md || echo "changed since: image/README.md (documentation, /usr/share/doc/tgos)"
  find . -type f | while read -r f; do cmp -s "/$f" "$f" || echo "changed since: image/files/${f#./}"; done
  diff -rq /usr/lib/tgos/src /repo/src -x __pycache__ -x "*.egg-info" | sed "s#^Files /usr/lib/tgos/.* and /repo/\(.*\) differ#changed since: \1#"
  diff -rq /usr/lib/tgos/data /repo/data | sed "s#^Files /usr/lib/tgos/.* and /repo/\(.*\) differ#changed since: \1#"' 2>&1 | grep -v "INFO Not"
