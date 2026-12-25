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
# universalblue). Nothing is enrolled silently and no other key is ever queued. The interactive installer shows the
# questions and the answers before it restarts (image/installer/product, the add-on org_tgos_kernel_key).

# TGOS starts its desktop, however it was installed. Without this line Anaconda gives a system that was installed in
# text mode, or from another PC (RDP), a text login instead.
xconfig --startxonboot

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

# The same key as a file on the EFI partition. MokManager's "Enroll key from disk" finds it there at once and asks
# for no password: the way back for everybody who has missed the question of the first start (TGOS's boot menu has an
# entry that leads to it). MokManager lists only names that end in .cer, .der or .crt. `tgos bootentries regenerate`
# keeps exactly this file up to date on installed systems, so the name stands in src/tgos/bootentries.py too. Not
# fatal: without it the installation is as good as before.
%post --log=/root/tgos-ks-key-file.log
set -u
KEY=/etc/pki/akmods/certs/akmods-ublue.der; FILE=/boot/efi/TGOS-KERNEL-KEY.cer
# -T on both: a folder under either name is refused, never written into or moved onto the key's name (final reviews, L-1 and B-3).
if ! mountpoint -q /boot/efi; then
  echo "TGOS: no EFI partition at /boot/efi - no key file"
elif cmp -s "$KEY" "$FILE" || { cp -T "$KEY" "$FILE.new" && mv -fT "$FILE.new" "$FILE" && cmp "$KEY" "$FILE"; }; then
  echo "TGOS: the kernel key is on the EFI partition as ${FILE##*/}"
else
  [ -d "$FILE.new" ] || rm -f "$FILE.new"
  echo "TGOS: WARNING: the kernel key could not be copied to the EFI partition; TGOS tries again at its first start"
  # A file under the key's name that is not the key must not stay: the guide sends people to enroll that file. Only this one
  # file is removed, and only if it is a file; nothing else on the partition is touched (it is shared with Windows).
  if [ -f "$KEY" ] && [ -f "$FILE" ] && ! cmp -s "$KEY" "$FILE"; then
    rm -f "$FILE" && echo "TGOS: removed ${FILE##*/} from the EFI partition: it was not this key" \
      || echo "TGOS: WARNING: ${FILE##*/} on the EFI partition is not this key, and it could not be removed"
  fi
fi
%end

# The installer writes the language in quotes, LANG="de_DE.UTF-8". That is allowed, but KDE's login screen (plasma-login-manager 6.8.4, Auth.cpp) takes the
# quotes for a part of the name, finds no such language and says so at every start (D-384). `localectl` writes the same line without them.
%post --log=/root/tgos-ks-language.log
sed -i -E 's/^([A-Z_]+)="([A-Za-z0-9_.@-]+)"$/\1=\2/' /etc/locale.conf && cat /etc/locale.conf
%end
