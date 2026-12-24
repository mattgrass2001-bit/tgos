#!/usr/bin/env bash
# Puts the everyday programs into the image: the packages of rpms.txt, which fetch.sh has brought. image/Containerfile runs it as a layer of its own, before all of TGOS's files, so that
# a new version of TGOS on the same base loads none of this again. No network, and the same bytes each time.
#
# usage: packaging/apps/packages.sh         KEEP_NEWER=1 (a test image that has them already): other versions of ours may be exchanged
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
stop() { echo "packaging/apps: $*" >&2; exit 1; }

cd "$here/rpms" 2>/dev/null || stop "no packages here: packaging/apps/fetch.sh brings them before the build"
sed -nE 's|^([0-9a-f]{64})  [^ ]*/([^ /]*)  .*|\1  \2|p' ../rpms.txt | sha256sum --check --quiet --strict || stop "not the packages of rpms.txt"
files=(*.rpm)
(( ${#files[@]} == $(grep -cE '^[0-9a-f]{64}  ' ../rpms.txt) )) || stop "more packages than rpms.txt names"
key=$(sed -n 's/^base .* key //p' ../rpms.txt)
[[ $(rpm -qp --qf '%{RSAHEADER:pgpsig}%{OPENPGP:pgpsig}\n' "${files[@]}" | grep -c "$key") == "${#files[@]}" ]] || stop "a package that another key than Fedora's has signed"
said=$(rpmkeys --checksig "${files[@]}" 2>&1) && ! grep -v ': digests signatures OK$' <<<"$said" >&2 || stop "a package without Fedora's signature"

new=() other=()
while read -r name version; do
  now=$(rpm -q --qf '%{EPOCHNUM}:%{VERSION}-%{RELEASE}\n' "$name") || { new+=("$name"); continue; }
  [[ $now == "$version" ]] || other+=("$name ($now, not $version)")
done < <(rpm -qp --qf '%{NAME} %{EPOCHNUM}:%{VERSION}-%{RELEASE}\n' "${files[@]}")
(( ${#other[@]} == 0 )) || [[ ${KEEP_NEWER:-} ]] || stop "the base has these itself now, write the list anew with choose.sh: ${other[*]}"
if (( ${#new[@]} + ${#other[@]} )); then
  # rpm writes the time of the installation into its list; the newest package's own time instead of the clock's
  SOURCE_DATE_EPOCH=$(rpm -qp --qf '%{BUILDTIME}\n' "${files[@]}" | sort -n | tail -1); export SOURCE_DATE_EPOCH
  rpm --upgrade --oldpackage --replacepkgs "${files[@]}"
  # the list's index still has a random number of this installation. Whoever opens the list next writes the index anew, without one; with it no two builds would be the same image
  rpm --query rpm >/dev/null
  [[ ! -e /usr/share/rpm/rpmdb.sqlite-shm || -z $(od -An -v -tx1 -j32 -N8 /usr/share/rpm/rpmdb.sqlite-shm | tr -d ' 0\n') ]] || stop "rpm's list would be another one with each build"
  # rpm-ostree reads what belongs to the system, and not to a person's own packages, in a second list. In the base both are one file
  for f in /usr/share/rpm/rpmdb.sqlite*; do
    [[ ! -e /usr/lib/sysimage/rpm-ostree-base-db ]] || ln -f "$f" "/usr/lib/sysimage/rpm-ostree-base-db/${f##*/}"
  done
fi
echo "packaging/apps: ${#files[@]} packages of Fedora: ${#new[@]} new, ${#other[@]} exchanged"
