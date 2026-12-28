mkdir -p "$R/usr/lib/tgos" "$R/usr/libexec/tgos"; cp -r "$REPO/src" "$R/usr/lib/tgos/src"; cp "$REPO"/image/files/usr/libexec/tgos/* "$R/usr/libexec/tgos/"
TGOS_PYTHONPATH=/usr/lib/tgos/src bash "$REPO/packaging/dashboard/install.sh" "$R" >/dev/null
[ -z "${MUTE:-}" ] || { mkdir -p "$R/etc/xdg"; printf '\n[Applications][%s]\nShowPopups=false\n' $MUTE >> "$R/etc/xdg/plasmanotifyrc"; }
