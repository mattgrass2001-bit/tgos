# TGOS installer fragment: INTERACTIVE installer ISO (the deliverable).
#
# With user kickstart contents, bootc-image-builder puts only the payload command (ostreecontainer
# --url=/run/install/repo/container --transport=oci) and its `bootc switch` %post into osbuild-base.ks and appends
# these fragments. Because nothing here selects a disk, a language or a user, Anaconda asks for all of that
# interactively; nothing is erased without the person installing choosing it. The screens for language, keyboard and
# time zone exist only because lab/image-iso.sh enables two more Anaconda modules. (Without user contents
# bootc-image-builder would generate an UNATTENDED kickstart instead: clearpart --all + autopart + reboot.)
#
# Secure Boot: the TGOS kernel and kernel modules are Bazzite's, signed by the Universal Blue kernel key
# (/etc/pki/akmods/certs/akmods-ublue.der, DEVELOPMENT.md D-002), which shim trusts only once it is enrolled as a
# Machine Owner Key. Like Bazzite's own installer, this %post QUEUES that enrollment when Secure Boot is on; it only
# takes effect after the person at the machine confirms it in MokManager on the next boot ("Enroll MOK", password
# universalblue). Nothing is enrolled silently and no other key is ever queued.
%post --erroronfail --log=/root/tgos-ks-mok.log
set -u
KEY=/etc/pki/akmods/certs/akmods-ublue.der
# mokutil needs efivarfs; Anaconda normally mounts it into the target, mount it here if it did not.
if [ -d /sys/firmware/efi ] && [ -z "$(ls -A /sys/firmware/efi/efivars 2>/dev/null)" ]; then
  mount -t efivarfs efivarfs /sys/firmware/efi/efivars 2>/dev/null || true
fi
if [ ! -d /sys/firmware/efi ]; then
  echo "TGOS: legacy BIOS boot - no Secure Boot, no MOK enrollment queued"
elif [ ! -f "$KEY" ]; then
  echo "TGOS: $KEY missing from the installed image - cannot queue MOK enrollment"
elif ! mokutil --sb-state 2>/dev/null | grep -q "SecureBoot enabled"; then
  echo "TGOS: Secure Boot is off - no MOK enrollment queued (later: ujust enroll-secure-boot-key)"
elif mokutil --test-key "$KEY" 2>&1 | grep -qi "already enrolled"; then
  echo "TGOS: Universal Blue kernel key already enrolled as a MOK"
else
  mokutil --timeout -1 || true
  if printf 'universalblue\nuniversalblue\n' | mokutil --import "$KEY"; then
    echo "TGOS: MOK enrollment of the Universal Blue kernel key queued - confirm it in MokManager at the next boot (password: universalblue)"
  else
    echo "TGOS: WARNING: could not queue the MOK enrollment; run 'ujust enroll-secure-boot-key' after installation"
  fi
fi
%end
