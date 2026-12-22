#!/bin/bash
# soft-disk.sh STORE INSTALLED.raw DISK.raw: a disk of install-disk.sh made ready for soft PCs (pc.py). LAB ONLY, as root. Needs rpmbuild and createrepo_c.
# uupd's limits for a busy computer go up, because other soft PCs keep this machine busy. Two made-up packages lie in a repository on the disk
# (/var/tgos-lab-repo), which is then its only one, so that `rpm-ostree install` works without the internet:
#   cowsay         an ordinary small package (the name that lab/edge-cases.py installs)
#   tgos-lab-tool  owns /usr/share/tgos-lab-tool/file, as the version "clash" of images.py does: with it that update cannot be put together
set -euo pipefail
STORE=$1 DISK=$3
cp --reflink=auto --sparse=always "$2" "$DISK"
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
sed -i -E 's/^\[(fedora|updates|updates-archive)\]$/&\nenabled=0/' "$D"/etc/dnf/repos.override.d/99-config_manager.repo      # their files are in /usr
rm -rf ostree/deploy/default/var/tgos-lab-repo; cp -r "$STORE/repo" ostree/deploy/default/var/tgos-lab-repo
printf '[tgos-lab]\nname=LAB ONLY\nbaseurl=file:///var/tgos-lab-repo\nenabled=1\ngpgcheck=0\nmetadata_expire=never\n' >"$D/etc/yum.repos.d/tgos-lab.repo"
mkdir -p "$D/etc/uupd"; echo '{"checks": {"hardware": {"enable": true, "bat-min-percent": 20, "cpu-max-percent": 101, "mem-max-percent": 101, "net-max-bytes": 1000000000}}, "modules": {"distrobox": {"disable": true}, "fwupd": {"disable": true}}}' >"$D/etc/uupd/config.json"
echo "packages: $(ls ostree/deploy/default/var/tgos-lab-repo)"
