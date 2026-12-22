#!/bin/bash
# extra-packages.sh STORE DISK: two made-up packages in a repository on the installed disk (/var/tgos-lab-repo), which is then its only one, so
# that `rpm-ostree install` works without the internet. LAB ONLY, as root; DISK is not in use. Needs rpmbuild and createrepo_c.
#   cowsay         an ordinary small package (the name that lab/edge-cases.py installs)
#   tgos-lab-tool  owns /usr/share/tgos-lab-tool/file, as the version "clash" of images.py does: with it that update cannot be put together
set -euo pipefail
STORE=$1 DISK=$2
W=$(mktemp -d); L=
clean() { cd /; umount "$W/m" 2>/dev/null || :; [[ -n $L ]] && { delpart "$L" 3 || :; losetup -d "$L" || :; }; rm -rf "$W"; }
trap clean EXIT
if [[ ! -d $STORE/repo/repodata ]]; then
	for p in cowsay tgos-lab-tool; do
		cat >"$W/$p.spec" <<-S
			Name: $p
			Version: 1
			Release: 1
			Summary: LAB ONLY
			License: Apache-2.0
			BuildArch: noarch
			%description
			LAB ONLY
			%install
			mkdir -p %{buildroot}/usr/share/$p; echo "the package has this file" >%{buildroot}/usr/share/$p/file
			%files
			/usr/share/$p
		S
		rpmbuild --quiet --define "_topdir $W/rpm" --define "_binary_payload w1.gzdio" -bb "$W/$p.spec"
	done
	mkdir -p "$STORE/repo"; cp "$W"/rpm/RPMS/noarch/*.rpm "$STORE/repo/"; createrepo_c -q "$STORE/repo"
fi
L=$(losetup -f --show "$DISK"); read -r A B < <(sgdisk -i3 "$DISK" | awk '/First/ {a = $3} /Last/ {print a, $3}'); addpart "$L" 3 "$A" $((B - A + 1))
mkdir "$W/m"; mount -o subvol=root "${L}p3" "$W/m"
cd "$W/m"; D=$(ls -d ostree/deploy/default/deploy/*.0)
sed -i 's/^enabled *=.*/enabled=0/' "$D"/etc/yum.repos.d/*.repo
rm -rf ostree/deploy/default/var/tgos-lab-repo; cp -r "$STORE/repo" ostree/deploy/default/var/tgos-lab-repo
printf '[tgos-lab]\nname=LAB ONLY\nbaseurl=file:///var/tgos-lab-repo\nenabled=1\ngpgcheck=0\nmetadata_expire=never\n' >"$D/etc/yum.repos.d/tgos-lab.repo"
echo "packages: $(ls ostree/deploy/default/var/tgos-lab-repo)"
