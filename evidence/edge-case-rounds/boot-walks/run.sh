#!/bin/bash
# run.sh CHECKOUT [FIRST_SEED [SECONDS]]: random walks through the boot menu with the program of that checkout, and with 0.1.10's where a walk has an older version in the menu.
# Two walks run at the same time. The output ends in walks-0.txt and walks-1.txt in a new folder, whose name is printed. Nothing outside that folder is written.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd); repo=$(cd "$1" && pwd); first=${2:-1}; secs=${3:-100}
dir=$(mktemp -d); mkdir -p "$dir"/{new,old,home,run,repo/data}
cp "$here"/{walk,world}.py "$dir"
cp "$repo"/image/files/usr/libexec/tgos/tgos-failed-updates "$dir/new/"
git -C "$repo" show v0.1.10:image/files/usr/libexec/tgos/tgos-failed-updates > "$dir/old/tgos-failed-updates"
cp "$repo"/data/update-source.json "$dir/repo/data/"
cd "$dir"; export HOME=$dir/home XDG_RUNTIME_DIR=$dir/run SECS=$secs
for i in 0 1; do python3 walk.py $((first + i * 100000)) 100000 > "walks-$i.txt" 2>&1 & done
wait; head -2 walks-?.txt; echo "$dir"
