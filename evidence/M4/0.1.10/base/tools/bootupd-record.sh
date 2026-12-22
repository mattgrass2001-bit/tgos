set -u
export RPM_SEQUOIA_CRYPTO_POLICY=/usr/share/crypto-policies/DEFAULT/rpm-sequoia.txt
cd /
state() { # an updated PC with GRUB 2.12-83 and shim 16.1-7, as bootupd 0.3.2 writes it
  mkdir -p /boot; cat > /boot/bootupd-state.json <<'J'
{"installed":{"EFI":{"meta":{"timestamp":"2026-11-30T00:00:00Z","version":"grub2-1:2.12-83.fc45,shim-16.1-7","versions":[{"name":"grub2","rpm_evr":"1:2.12-83.fc45"},{"name":"shim","rpm_evr":"16.1-7"}]},"filetree":null,"adopted-from":null}},"pending":null,"static-configs":null}
J
}
ask() { state; INVOCATION_ID=x bootupctl status 2>&1 | grep -E "^Component|Installed|Update"; rm -f /boot/bootupd-state.json; }
records() { grep -ho '"timestamp":"[^"]*","version":"[^"]*"' usr/lib/bootupd/updates/*.json; }
echo "$ bootupctl --version"; bootupctl --version
echo "$ rpm -q grub2-efi-x64 grub2-tools shim-x64"; rpm -q grub2-efi-x64 grub2-tools shim-x64
echo "$ ls usr/lib/efi/*"; ls usr/lib/efi/*
echo "--- the records before"; records
echo "--- bootupctl status on a PC with 2.12-83"; ask
echo "--- bootupd-record.py --check"; python3 -I /run/ctx/build/bootupd-record.py --check; echo "exit $?"
echo "--- bootupd-record.py"; python3 -I /run/ctx/build/bootupd-record.py; echo "exit $?"
echo "--- the records after"; records
echo "--- bootupctl status on a PC with 2.12-83"; ask
echo "--- bootupd-record.py --check"; python3 -I /run/ctx/build/bootupd-record.py --check; echo "exit $?"
