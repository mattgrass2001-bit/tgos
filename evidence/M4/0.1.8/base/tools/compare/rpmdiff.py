#!/usr/bin/env python3
"""TGOS 0.1.8 base move, plan step 3: the package lists of an old and a new base.

  python3 -B -I rpmdiff.py OLD.txt NEW.txt

Each file holds `rpm -qa --qf '%{NAME}\\t%{EPOCHNUM}:%{VERSION}-%{RELEASE}\\t%{ARCH}\\n'` of one image. Prints the counts
(added, removed, changed, same), then every change of a package that TGOS depends on or that matters for security
(SECURITY below), then every change. A package name with several architectures is compared per name.arch.
"""
import re
import sys
from pathlib import Path

SECURITY = re.compile(r"^(kernel.*|shim.*|grub2.*|systemd.*|dracut.*|ostree.*|rpm-ostree.*|bootc.*|bootupd.*|greenboot.*|uupd|podman.*|buildah.*"
                      r"|skopeo.*|containers-common.*|container-selinux|composefs.*|crun|runc|conmon|netavark|aardvark-dns|selinux-policy.*"
                      r"|policycoreutils.*|libselinux.*|libsemanage|setools.*|openssl.*|gnutls.*|nss|nss-.*|crypto-policies.*|ca-certificates"
                      r"|sudo.*|polkit.*|pam|pam-.*|shadow-utils.*|util-linux.*|tpm2-.*|tss2.*|mokutil|kmod.*|efibootmgr|efivar.*|fwupd.*"
                      r"|sbsigntools|pesign|cryptsetup.*|audit.*|glibc.*|python3|python3-libs|python3-cryptography|python3-pyyaml|openssh.*"
                      r"|firewalld.*|linux-firmware.*|.*-firmware|microcode_ctl|nvidia.*|kmod-nvidia.*|akmods.*|ublue-os-.*|bazzite-.*|just"
                      r"|flatpak.*|rpm|rpm-libs|rpm-.*|libdnf.*|dnf.*|keyutils.*|ima-evm-utils.*|libbpf|bpftool|iptables.*|nftables|wireguard-tools"
                      r"|gamescope.*|steam.*|krb5.*|libssh.*|curl|libcurl.*|gnupg2.*|gpgme.*|sequoia.*|rpm-sequoia.*)$")


def load(path: Path) -> dict[str, str]:
    out = {}
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        name, evr, arch = line.split("\t")
        key = f"{name}.{arch}"
        out[key] = evr if key not in out else out[key] + " + " + evr      # installonly packages: several versions
    return out


def main() -> int:
    old, new = load(Path(sys.argv[1])), load(Path(sys.argv[2]))
    added = sorted(set(new) - set(old))
    removed = sorted(set(old) - set(new))
    changed = sorted(k for k in set(old) & set(new) if old[k] != new[k])
    same = len(set(old) & set(new)) - len(changed)
    print(f"packages: old {len(old)}, new {len(new)}; added {len(added)}, removed {len(removed)}, changed {len(changed)}, same {same}")
    name = lambda k: k.rsplit(".", 1)[0]
    print("\n--- security-relevant or TGOS-relevant (name matches SECURITY in rpmdiff.py)")
    for k in added:
        if SECURITY.match(name(k)):
            print(f"  added    {k} {new[k]}")
    for k in removed:
        if SECURITY.match(name(k)):
            print(f"  removed  {k} {old[k]}")
    for k in changed:
        if SECURITY.match(name(k)):
            print(f"  changed  {k} {old[k]} -> {new[k]}")
    print("\n--- every change")
    for k in added:
        print(f"  added    {k} {new[k]}")
    for k in removed:
        print(f"  removed  {k} {old[k]}")
    for k in changed:
        print(f"  changed  {k} {old[k]} -> {new[k]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
