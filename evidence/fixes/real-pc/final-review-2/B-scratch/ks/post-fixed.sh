set -u
KEY=/tmp/review-B-scratch/ks/key.der; FILE=/tmp/review-B-scratch/ks/boot/efi/TGOS-KERNEL-KEY.cer
if ! true; then
  echo "TGOS: no EFI partition at /boot/efi - no key file"
elif cmp -s "$KEY" "$FILE" || { cp -T "$KEY" "$FILE.new" && mv -fT "$FILE.new" "$FILE" && cmp "$KEY" "$FILE"; }; then
  echo "TGOS: the kernel key is on the EFI partition as ${FILE##*/}"
else
  rm -f "$FILE.new"
  echo "TGOS: WARNING: the kernel key could not be copied to the EFI partition; TGOS tries again at its first start"
  # A file under the key's name that is not the key must not stay: the guide sends people to enrol that file. Only this one
  # file is removed, and only if it is a file; nothing else on the partition is touched (it is shared with Windows).
  if [ -f "$KEY" ] && [ -f "$FILE" ] && ! cmp -s "$KEY" "$FILE"; then
    rm -f "$FILE" && echo "TGOS: removed ${FILE##*/} from the EFI partition: it was not this key" \
      || echo "TGOS: WARNING: ${FILE##*/} on the EFI partition is not this key, and it could not be removed"
  fi
fi
