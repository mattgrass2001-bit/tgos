#!/usr/bin/env bash
# Build a TGOS release candidate in the lab and publish it to the lab registry. Stops at the first failed step.
#
#   lab/release-build.sh [--skip-tests] [--skip-nvidia] [--tests-only]
#
# The version comes from src/tgos/__init__.py; image/Containerfile must name the same one.
#   1. unit tests; one that skips itself for a reason that is not in tests/allowed-skips.txt stops the build (--tests-only: nothing else)
#   2. freeze the code under $LAB_ROOT/snap/release-<version> and restart the lab verifier (port 8080, same key) from it,
#      so that the verifier used for the release tests is exactly this version's code
#   3. desktop image localhost/tgos:<version> with a --no-cache rebuild that must be bit-identical, and the NVIDIA-open
#      image localhost/tgos-nvidia:<version>; lab/release_judge.py checks lint, untouched boot payload and the
#      shim/GRUB reference lists for both; lab/image-helper-test.sh runs the update helper of the desktop image against
#      the real bootc, ostree and rpm-ostree daemon (the helper is the same file in both images), and
#      lab/github-scripts-test.sh runs the scripts that sign and publish on GitHub with the real skopeo against a
#      throw-away registry
#   4. publish to registry.tgos.lab:5000, signed with the LAB update key: tgos:<version> (plus tgos:unsigned and
#      tgos:foreign for the negative update test) and tgos-nvidia:<version>
# Evidence: evidence/M4/<version>/{desktop,nvidia-open}/, unit-tests.txt, release.txt. Next step: lab/release-test.sh.
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
need podman skopeo curl python3 rsync

TESTS=1; NVIDIA=1; TESTS_ONLY=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --skip-tests) TESTS=0; shift ;;
    --skip-nvidia) NVIDIA=0; shift ;;
    --tests-only) TESTS_ONLY=1; shift ;;
    -h|--help) sed -n '2,18p' "$0"; exit 0 ;;
    *) die "unknown option $1" ;;
  esac
done

source "$REPO/lab/bases.sh"
REG=registry.tgos.lab:5000
KEYS="$LAB_KEYS/image-signing"
VER=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$REPO/src/tgos/__init__.py")
[[ "$VER" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || die "cannot read a release version from src/tgos/__init__.py ('$VER')"
grep -qx "ARG TGOS_VERSION=$VER" "$REPO/image/Containerfile" \
  || die "image/Containerfile does not say 'ARG TGOS_VERSION=$VER' ($(grep -E '^ARG TGOS_VERSION' "$REPO/image/Containerfile"))"
EV="$REPO/evidence/M4/$VER"
mkdir -p "$EV"
# release.txt is written at the end: a build that stops at a step must not leave the record of an earlier build that finished (fifth review, HARN-8)
(( TESTS_ONLY )) || rm -f "$EV/release.txt"
curl -fs "http://$REG/v2/" >/dev/null || die "the lab registry is not running (lab/image-update-test.sh registry)"
quiet() { grep -v "INFO Not using native diff" || true; }

log "TGOS $VER: release build"
if (( TESTS )); then
  log "unit tests"
  # pytest keeps every test's folder, and the lab's /tmp is memory: 27,263 tests left 8 GB there, and the kernel ended the lab's container when the first PC started beside them.
  T=$(mktemp -d /tmp/ut-XXXXXX); rc=0                                            # no dot: a test makes a kernel word of its path
  ( cd "$REPO" && PYTHONPATH=src python3 -m pytest -q -rfEs -p no:cacheprovider --basetemp="$T/t" tests/ bench/tests/ ) >"$EV/unit-tests.txt" 2>&1 || rc=1
  log "the tests' folders took $(du -sm "$T" 2>/dev/null | cut -f1) MB; $(rm -rf --one-file-system "$T" 2>/dev/null || true; du -sm "$T" 2>/dev/null | cut -f1 | grep . || echo 0) MB are left"
  (( rc == 0 )) \
    || { grep -aE '^(FAILED|ERROR) ' "$EV/unit-tests.txt" | cut -c1-300 | head -60 || true; tail -1 "$EV/unit-tests.txt"; die "unit tests failed ($EV/unit-tests.txt)"; }
  tail -1 "$EV/unit-tests.txt"
  python3 -I "$REPO/tools/skips.py" "$EV/unit-tests.txt" || die "unit tests were left out ($EV/unit-tests.txt)"
fi
(( ! TESTS_ONLY )) || exit 0

SNAPDIR="$LAB_ROOT/snap/release-$VER"
log "freezing the code in $SNAPDIR and restarting the lab verifier from it"
mkdir -p "$SNAPDIR"
for d in src tests image lab data tools packaging bench; do
  rsync -a --delete --exclude __pycache__ "$REPO/$d/" "$SNAPDIR/$d/"
done
bash "$SNAPDIR/lab/verifier-start.sh" 8080 >"$EV/verifier.json" 2>/dev/null
grep -q "\"version\": *\"$VER\"" "$EV/verifier.json" || die "the verifier on 8080 does not report version $VER ($EV/verifier.json)"

log "building the desktop image (with a bit-identical rebuild check)"
"$REPO/lab/image-build.sh" --tag "localhost/tgos:$VER" --build-id release --no-cache --evidence "$EV/desktop" --repro-check 2>&1 | quiet | tail -4
python3 -I "$REPO/lab/release_judge.py" build "$EV/desktop" --repro --release | tee "$EV/desktop/judged.txt"
grep -q '^RESULT: PASS' "$EV/desktop/judged.txt" || die "the desktop image did not pass its build checks"
log "the update helper of the image against the real bootc, ostree and rpm-ostree daemon"
"$REPO/lab/image-helper-test.sh" "localhost/tgos:$VER" --out "$EV/helper.txt" | tail -3
grep -q '^RESULT: PASS' "$EV/helper.txt" || die "the update helper did not pass with the real programs (see $EV/helper.txt)"
log "the signing and publishing scripts of GitHub with the real skopeo, against a throw-away registry"
"$REPO/lab/github-scripts-test.sh" --out "$EV/github-scripts.txt" | tail -2
grep -q '^RESULT: PASS' "$EV/github-scripts.txt" || die "the publishing scripts did not pass with the real skopeo (see $EV/github-scripts.txt)"
if (( NVIDIA )); then
  log "building the NVIDIA-open image"
  "$REPO/lab/image-build.sh" --tag "localhost/tgos-nvidia:$VER" --build-id release --no-cache --base "$NVIDIA_BASE" --variant nvidia-open \
    --evidence "$EV/nvidia-open" 2>&1 | quiet | tail -3
  python3 -I "$REPO/lab/release_judge.py" build "$EV/nvidia-open" --release | tee "$EV/nvidia-open/judged.txt"
  grep -q '^RESULT: PASS' "$EV/nvidia-open/judged.txt" || die "the NVIDIA image did not pass its build checks"
fi

log "publishing to $REG (lab update key)"
"$REPO/lab/image-update-test.sh" publish "localhost/tgos:$VER" 2>&1 | quiet
digest() { skopeo inspect --tls-verify=false "docker://$REG/$1:$VER" | python3 -c 'import json,sys; print(json.load(sys.stdin)["Digest"])'; }
if (( NVIDIA )); then
  skopeo copy --quiet --dest-tls-verify=false --dest-compress-format zstd --dest-compress-level 3 \
    --sign-by-sigstore-private-key "$KEYS/tgos-lab-updates.private" --sign-passphrase-file "$KEYS/tgos-lab-updates.pass" \
    "containers-storage:localhost/tgos-nvidia:$VER" "docker://$REG/tgos-nvidia:$VER" 2>&1 | quiet
fi
{
  echo "# TGOS $VER release build, $(date -Is) (lab/release-build.sh; LAB registry and LAB signing key)"
  echo "verifier code: $SNAPDIR"
  echo "update helper with the real programs: $(tail -1 "$EV/helper.txt")"
  echo "desktop:     localhost/tgos:$VER id $(podman image inspect "localhost/tgos:$VER" --format '{{.Id}}') registry $(digest tgos)"
  (( NVIDIA )) && echo "nvidia-open: localhost/tgos-nvidia:$VER id $(podman image inspect "localhost/tgos-nvidia:$VER" --format '{{.Id}}') registry $(digest tgos-nvidia)"
  (( TESTS )) && echo "unit tests:  $(tail -1 "$EV/unit-tests.txt")"
  echo "RESULT: PASS"
} | tee "$EV/release.txt"
