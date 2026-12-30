#!/usr/bin/env bash
# The last step of the layer with the packages (image/Containerfile), after rpm has exchanged or added some: makes rpm's list the same in each build, and for rpm-ostree too.
#
# usage: packaging/rpm-list.sh
set -euo pipefail
list=/usr/share/rpm/rpmdb.sqlite
# The list's index still has a random number of the last installation. Whoever opens the list next writes the index anew, without one; with it no two builds would be the same image
rpm --query rpm >/dev/null
[[ ! -e $list-shm || -z $(od -An -v -tx1 -j32 -N8 "$list-shm" | tr -d ' 0\n') ]] || { echo "packaging/rpm-list.sh: rpm's list would be another one with each build" >&2; exit 1; }
# rpm-ostree reads what belongs to the system, and not to a person's own packages, in a second list. In the base both are one file
for f in "$list"*; do
  other=/usr/lib/sysimage/rpm-ostree-base-db/${f##*/}
  [[ ! -e ${other%/*} || $f -ef $other ]] || ln -f "$f" "$other"
done
