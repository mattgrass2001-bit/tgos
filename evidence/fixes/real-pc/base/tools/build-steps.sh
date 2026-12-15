#!/usr/bin/env bash
# All steps of the build (image/build/build.sh) and bootc's own checks on both bases, in a container that is thrown away, without the slow commit of an image: build-steps.sh REPO LOGS
REPO=${1:?}; LOGS=${2:?}; source "$REPO/lab/bases.sh"; mkdir -p "$LOGS"; bad=0
echo "# $(date -u +%Y-%m-%dT%H:%M:%SZ) VIRTUAL: image/build/build.sh of the work tree and \`bootc container lint\`, in a container of each base; no image is made of it"
for v in desktop nvidia-open; do
  base=$DESKTOP_BASE; [[ $v == desktop ]] || base=$NVIDIA_BASE
  echo; echo "## $v: $base"; start=$SECONDS
  podman run --rm --network=none -v "$REPO:/ctx:ro" --tmpfs /run --tmpfs /tmp --tmpfs /var/tmp --tmpfs /var/cache -e CTX=/ctx -e BASE_IMAGE="$base" -e TGOS_VERSION=0.1.8 \
    -e TGOS_IMAGE_VERSION=45.20261207-tgos.0.1.8 -e TGOS_BUILD_ID=steps-only -e TGOS_VARIANT="$v" "$base" \
    bash -c 'bash /ctx/image/build/build.sh && bootc container lint' >"$LOGS/build-steps-$v.log" 2>&1; rc=$?
  grep -E "^(gen-kargs|rollback-check|udev-check): |^boot path digest|^Checks (passed|skipped)|^(error|Error|Lint)" "$LOGS/build-steps-$v.log" | cut -c1-300
  echo "exit $rc after $((SECONDS - start)) seconds; the whole log has $(wc -l <"$LOGS/build-steps-$v.log") lines"; (( rc == 0 )) || bad=1
done
echo; (( bad )) && echo "RESULT: FAIL" || echo "RESULT: PASS"
