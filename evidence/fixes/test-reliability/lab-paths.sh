#!/bin/bash
# Replays the failure on the development PC: /srv/tgos-lab exists there and parts of it belong to root, and the unit tests that read
# lab-only files stopped with PermissionError. Needs root and util-linux's unshare. The lab's folders are made on a tmpfs over /srv in
# a mount namespace of their own, so the real /srv (and a real lab under it) is never touched. The tests run as `nobody`.
# Usage, from the repository's root (a folder `nobody` can read):  sudo bash evidence/fixes/test-reliability/lab-paths.sh [REV]
# REV: run the three test files of that commit, with everything else from the working tree (for example 3b825ae, dev before the fix).
set -euo pipefail
rev=${1:-}
repo=$(pwd -P)
files="tests/test_boot_path.py tests/test_bootpath_anchor.py tests/test_round4c.py"
exec unshare -m --propagation private bash -c '
set -euo pipefail
mount -t tmpfs -o mode=0755 tmpfs /srv
mkdir -p /srv/tgos-lab/keys-src /srv/tgos-lab/r3anchor-grub /srv/tgos-lab/kernels
chmod 700 /srv/tgos-lab/keys-src /srv/tgos-lab/r3anchor-grub /srv/tgos-lab/kernels
src='"$repo"'
src_repo='"$repo"'
if [ -n "'"$rev"'" ]; then
    src=$(mktemp -d); chmod 755 "$src"
    for e in "$src_repo"/* "$src_repo"/.[!.]*; do [ "$(basename "$e")" = tests ] || ln -s "$e" "$src/"; done
    cp -r "$src_repo/tests" "$src/tests"; rm -f "$src/tests/lab_files.py"; chmod -R a+rX "$src/tests"
    for f in '"$files"'; do git -C "$src_repo" show "'"$rev"':$f" > "$src/$f"; done
fi
for lab_mode in 755 700; do
    chmod $lab_mode /srv/tgos-lab
    echo "## /srv/tgos-lab $lab_mode, its keys-src, r3anchor-grub and kernels 700 (root); the tests as nobody"
    su nobody -s /bin/bash -c "cd $src && PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider '"$files"' 2>&1 | grep -E \"^(ERROR|FAILED) |passed|failed|error\" | cut -c1-160"
done
'
