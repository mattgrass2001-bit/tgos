#!/usr/bin/env bash
# Puts what TGOS adds to the everyday programs into DESTDIR: which one opens what, how they look at first, and the button that brings a web browser. The programs themselves come before
# this, as packages of Fedora: packages.sh.
#
# usage: packaging/apps/install.sh DESTDIR
set -euo pipefail

DESTDIR="${1:?usage: install.sh DESTDIR}"
DESTDIR="${DESTDIR%/}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

cd "$HERE/files"
while IFS= read -r -d '' file; do
  mode=0644
  case $file in ./usr/libexec/*) mode=0755 ;; esac
  install -D -m "$mode" "$file" "$DESTDIR/$file"
done < <(find . -name __pycache__ -prune -o -type f -print0)
while IFS= read -r -d '' link; do
  mkdir -p "$DESTDIR/${link%/*}"
  cp -P --remove-destination "$link" "$DESTDIR/$link"
done < <(find . -type l -print0)

python3 -I -B "$HERE/tidy.py" "${DESTDIR:-/}"
python3 -I -B "$HERE/pdf_tools.py" "${DESTDIR:-/}"

# IBus's Korean begins with Latin letters, and a keyboard from elsewhere has no key to change that. English is one press of the Windows key and the space bar away
if [ -e "$DESTDIR/usr/share/glib-2.0/schemas/org.freedesktop.ibus.engine.hangul.gschema.xml" ]; then
  glib-compile-schemas --strict "$DESTDIR/usr/share/glib-2.0/schemas"
fi

# programs made with GTK know only what this list has, and rpm wrote it before our two stand-ins were there
update-desktop-database -q "$DESTDIR/usr/share/applications"
grep -q '^x-scheme-handler/https=.*zz\.tgos\.Browser\.desktop' "$DESTDIR/usr/share/applications/mimeinfo.cache"

python3 -I -B "$HERE/check.py" "${DESTDIR:-/}"
