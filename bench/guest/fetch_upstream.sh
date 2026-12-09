#!/usr/bin/env bash
# Fetch a PINNED upstream translation-layer release for the Direct3D tests and verify it before use.
#   fetch_upstream.sh vkd3d-proton [DEST]   -> DEST/vkd3d-proton-3.1/x64/{d3d12,d3d12core}.dll
#   fetch_upstream.sh dxvk [DEST]           -> DEST/dxvk-3.2/x64/*.dll
# Pins: release URL + SHA-256 as published in the GitHub release asset metadata (checked 2026-12-02). A mismatch
# aborts and deletes the download. Only needed where the distribution does not package the component (Fedora ships
# DXVK as wine-dxvk*, but not VKD3D-Proton). The archives contain Windows PE DLLs that run inside Wine only.
set -euo pipefail
WHAT="${1:?vkd3d-proton|dxvk}"; DEST="${2:-$HOME/.cache/tgos-bench/upstream}"
case "$WHAT" in
  vkd3d-proton)
    URL=https://github.com/HansKristian-Work/vkd3d-proton/releases/download/v3.1/vkd3d-proton-3.1.tar.zst
    SHA=b85ea8219b71093a3924913dd7aae6172333dc0c069983ed510816d67f02120b; DIR=vkd3d-proton-3.1 ;;
  dxvk)
    URL=https://github.com/doitsujin/dxvk/releases/download/v3.2/dxvk-3.2.tar.gz
    SHA=17449ed21602377971289eb2984750699825ac1bac3bbfa2426b2bba0f355692; DIR=dxvk-3.2 ;;
  *) echo "unknown component $WHAT" >&2; exit 2 ;;
esac
mkdir -p "$DEST"
f="$DEST/$(basename "$URL")"
if [[ -d "$DEST/$DIR/x64" ]]; then echo "present: $DEST/$DIR"; exit 0; fi
curl -sSfL --retry 3 -o "$f.part" "$URL"
got="$(sha256sum "$f.part" | cut -d' ' -f1)"
if [[ "$got" != "$SHA" ]]; then rm -f "$f.part"; echo "SHA-256 MISMATCH for $URL: got $got want $SHA" >&2; exit 1; fi
mv "$f.part" "$f"
case "$f" in *.zst) tar -C "$DEST" --zstd -xf "$f" ;; *) tar -C "$DEST" -xzf "$f" ;; esac
echo "url=$URL"
echo "sha256=$got (verified against pin)"
echo "size=$(stat -c %s "$f")"
ls -la "$DEST/$DIR/x64"
