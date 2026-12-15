#!/usr/bin/bash
# build.sh step 3, verbatim loop, with the destination moved under $DEST (no other change)
set -euo pipefail
CTX=$1; DEST=$2
(cd "$CTX/image/files" && find . -type d -name __pycache__ -prune -o -type d -print) | while read -r d; do
  install -d -m 0755 "$DEST/$d"; done
(cd "$CTX/image/files" && find . -type d -name __pycache__ -prune -o -type f ! -name '*.pyc' -print) | while read -r f; do
  if [[ $f == ./usr/bin/gamemoderun && -e /usr/bin/gamemoderun ]]; then continue; fi
  case "$f" in
    ./usr/bin/*|./usr/libexec/*|./usr/lib/greenboot/green.d/*) mode=0755 ;;
    *) mode=0644 ;;
  esac
  install -m "$mode" "$CTX/image/files/$f" "$DEST/${f#./}"
done
