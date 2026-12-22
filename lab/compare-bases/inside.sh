#!/bin/bash
# Runs INSIDE a container of one base (podman run --rm --network=none, see common.sh inbox): what the image's own rpm and programs say.
#   inside.sh rpmqa       every package: NAME<TAB>EPOCH:VERSION-RELEASE<TAB>ARCH, sorted
#   inside.sh versions    the programs TGOS depends on: rpm -q and their own --version
#   inside.sh changelog   the newest entries of the kernel package's changelog
#   inside.sh nvidiaboot  which package owns /usr/bin/nvidia-boot-update, and what runs it (NVIDIA bases)
#   inside.sh updater     uupd and bazzite-updater: versions, uupd's flags and its effective configuration (uupd config-dump)
set -u
export LC_ALL=C
cmd() { echo "\$ $*"; "$@" 2>&1; echo "(exit status $?)"; }
case "${1:-}" in
rpmqa)
  rpm -qa --qf '%{NAME}\t%{EPOCHNUM}:%{VERSION}-%{RELEASE}\t%{ARCH}\n' | sort ;;
versions)
  cmd rpm -q bootc bootupd ostree ostree-libs rpm-ostree rpm-ostree-libs systemd systemd-udev dracut uupd greenboot podman buildah skopeo \
      containers-common containers-common-extra crun composefs kernel kernel-core kernel-modules shim-x64 grub2-efi-x64 grub2-tools mokutil \
      tpm2-tools python3 python3-cryptography python3-pyyaml util-linux just selinux-policy-targeted openssl kmod
  cmd bootc --version
  cmd ostree --version
  cmd rpm-ostree --version
  cmd systemctl --version
  cmd dracut --version
  cmd uupd --version
  cmd podman --version
  cmd buildah --version
  cmd skopeo --version
  cmd bootupctl --version
  cmd python3 --version
  cmd just --version
  echo "\$ rpm -q --provides podman skopeo buildah | grep -iE 'buildah|containers/(image|storage|common)|klauspost/compress'   (the Go libraries built into them)"
  rpm -q --provides podman skopeo buildah 2>&1 | grep -iE 'buildah|containers/(image|storage|common)|klauspost/compress|not installed' ;;
updater)
  cmd rpm -q uupd bazzite-updater
  cmd uupd --version
  echo "\$ uupd --help | sed -n '/^Flags:/,\$p'"
  uupd --help 2>&1 | sed -n '/^Flags:/,$p'
  cmd uupd config-dump
  cmd ls -la /etc/uupd /usr/lib/uupd ;;
nvidiaboot)
  cmd rpm -qf /usr/bin/nvidia-boot-update
  echo "\$ rpm -qa --qf '@@%{NAME}\n%{PRETRANS}\n%{PREIN}\n%{POSTIN}\n%{PREUN}\n%{POSTUN}\n%{POSTTRANS}\n[%{TRIGGERSCRIPTS}\n]' | (packages whose scripts name nvidia-boot-update)"
  rpm -qa --qf '@@%{NAME}\n%{PRETRANS}\n%{PREIN}\n%{POSTIN}\n%{PREUN}\n%{POSTUN}\n%{POSTTRANS}\n[%{TRIGGERSCRIPTS}\n]' 2>/dev/null \
    | awk '/^@@/{p=substr($0,3); next} /nvidia-boot-update/{print "  " p ": " $0}'
  echo "\$ grep -rlI nvidia-boot-update /usr/lib/systemd /usr/libexec /usr/bin /usr/sbin /usr/share/ublue-os /usr/lib/bootc /usr/lib/kernel /etc   (docs left out)"
  grep -rlI nvidia-boot-update /usr/lib/systemd /usr/libexec /usr/bin /usr/sbin /usr/share/ublue-os /usr/lib/bootc /usr/lib/kernel /etc 2>/dev/null | grep -v /docs/
  echo "\$ grep -n blacklist /usr/lib/modprobe.d/nvidia*.conf"
  grep -n blacklist /usr/lib/modprobe.d/nvidia*.conf 2>&1 ;;
changelog)
  cmd rpm -q kernel kernel-core
  echo "\$ rpm -q --changelog kernel | head -60"
  rpm -q --changelog kernel 2>&1 | head -60
  echo "\$ rpm -q --qf '%{SOURCERPM} %{BUILDHOST} %{BUILDTIME:date} %{PACKAGER} %{VENDOR} %{URL}\n' kernel-core"
  rpm -q --qf '%{SOURCERPM} %{BUILDHOST} %{BUILDTIME:date} %{PACKAGER} %{VENDOR} %{URL}\n' kernel-core 2>&1 ;;
*) echo "usage: inside.sh rpmqa|versions|changelog|nvidiaboot|updater" >&2; exit 2 ;;
esac
