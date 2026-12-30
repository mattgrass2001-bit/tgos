#!/usr/bin/env bash
# Brings what the compile step needs into DIR: the packages of packages.txt and the source archives of each part's sources.txt. It needs the network, so it runs before
# `podman build`, as any user, with nothing but bash, curl and the usual small programs (sha256sum, cp, mv). A file counts only with the checksum that its list gives.
#
# usage: packaging/look/build/fetch.sh DIR        with TGOS_BUILD_CACHE=FOLDER the files stay there too, and the next run takes them from there
set -euo pipefail
shopt -s nullglob

DIR=${1:?usage: fetch.sh DIR}
CACHE=${TGOS_BUILD_CACHE:-}
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
AT_ONCE=4
mkdir -p "$DIR" ${CACHE:+"$CACHE"}

sum_of() { sha256sum <"$1" | cut -d' ' -f1; }
good() { [[ -f $2 && $(sum_of "$2") == "$1" ]]; }

put() {  # put FILE FOLDER NAME: whole or not at all, also when two runs share the cache
  cp "$1" "$2/.$3.$BASHPID" && chmod 0644 "$2/.$3.$BASHPID" && mv -f "$2/.$3.$BASHPID" "$2/$3"
}

get() {  # get SUM ADDRESS...
  local sum=$1 name=${2##*/} from new round; shift
  ! good "$sum" "$DIR/$name" || return 0
  if [[ -n $CACHE ]] && good "$sum" "$CACHE/$name"; then put "$CACHE/$name" "$DIR" "$name"; return; fi
  new=$DIR/.$name.new
  for round in 1 2; do
    for from; do
      if ! curl -fsSL --retry 3 --connect-timeout 20 --speed-limit 1000 --speed-time 60 -o "$new" "$from"; then
        echo "$name: $from does not give it" >&2
      elif ! good "$sum" "$new"; then
        echo "$name: $from gives a file with the checksum $(sum_of "$new"), the list says $sum" >&2
      else
        put "$new" "$DIR" "$name"
        [[ -z $CACHE ]] || put "$new" "$CACHE" "$name"
        rm -f "$new"; return 0
      fi
    done
    [[ $round == 2 ]] || sleep 3
  done
  rm -f "$new"; return 1
}

source "$HERE/parts.sh"          # lists

lines=()
while read -r sum addresses; do
  [[ -z $sum || $sum == \#* ]] || lines+=("$sum $addresses")
done < <(cat "${lists[@]}")

for line in "${lines[@]}"; do
  while (( $(jobs -rp | wc -l) >= AT_ONCE )); do wait -n || true; done
  # shellcheck disable=SC2086
  get $line &
done
wait

# what counts is what lies there now, not what each download said
missing=()
for line in "${lines[@]}"; do
  read -r sum address _ <<<"$line"
  good "$sum" "$DIR/${address##*/}" || missing+=("${address##*/}")
done
(( ! ${#missing[@]} )) || { echo "packaging/look/build/fetch.sh: not fetched, or not the file of the list: ${missing[*]}" >&2; exit 1; }
echo "fetched for the compile step: ${#lines[@]} files in $DIR"
