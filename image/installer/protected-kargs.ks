# TGOS installer fragment (both ISO variants): make the FIRST boot of the installed system Protected Gaming Mode.
#
# bootc-image-builder's anaconda-iso installs the payload with the kickstart command `ostreecontainer`, which
# Anaconda (45.30) implements with `ostree container image deploy` + `ostree admin instutil set-kargs --merge
# <its own arguments>`. That path does NOT read bootc's /usr/lib/bootc/kargs.d (only `bootc install`,
# `bootc switch` and `bootc upgrade` do), and bootc later applies only kargs.d *changes* between images - so
# without this step an ISO-installed TGOS would never carry the protected parameters on its default entry.
# This %post applies the deployed image's kargs.d parameters the same way Anaconda applies its own (same command,
# same chroot), then re-reads the boot entry and fails the installation if any parameter is missing.
%post --erroronfail --log=/root/tgos-ks-protected-kargs.log
set -eu
python3 -I - <<'PY'
import glob, platform, subprocess, sys, tomllib

want = []
for f in sorted(glob.glob("/usr/lib/bootc/kargs.d/*.toml")):
    with open(f, "rb") as fh:
        data = tomllib.load(fh)
    arches = data.get("match-architectures")
    if arches is not None and platform.machine() not in arches:
        continue
    for k in data.get("kargs", []):
        want.extend(k.split())
if "tgos.mode=protected" not in want:
    sys.exit("TGOS: /usr/lib/bootc/kargs.d has no Protected Gaming Mode parameters - refusing to continue")

def entry_options():
    opts = []
    for f in sorted(glob.glob("/boot/loader/entries/*.conf")):
        for line in open(f):
            if line.startswith("options "):
                opts.append(line.split(None, 1)[1].split())
    if len(opts) != 1:
        sys.exit(f"TGOS: expected exactly one boot entry after installation, found {len(opts)}")
    return opts[0]

# Bazzite's hardware setup adds this parameter on every PC at the first start and restarts for it before anybody can log in. Adding it here spares an ordinary
# PC that restart, and whoever had to choose General mode for the first start is not thrown back into the protected entry that did not work (honest-machines
# review TLO-1). It is not a protected parameter: nothing is checked or fails because of it.
BAZZITE_FIRST_START = ["bluetooth.disable_ertm=1"]

have = entry_options()
missing = [k for k in want if k not in have]
extra = [k for k in BAZZITE_FIRST_START if k not in have]
print("kargs.d parameters:", " ".join(want))
print("already on the entry:", " ".join(k for k in want if k in have) or "(none)")
if missing or extra:
    print("applying:", " ".join(missing + extra))
    subprocess.run(["ostree", "admin", "instutil", "set-kargs", "--merge", *missing, *extra], check=True)
after = entry_options()
still = [k for k in want if k not in after]
if still:
    sys.exit("TGOS: protected parameters still missing from the boot entry: " + " ".join(still))
print("default boot entry now carries every Protected Gaming Mode parameter:", " ".join(after))
PY
%end

# General (developer) mode from the FIRST start on. TGOS's own service writes the General entry during every boot, so without this step a fresh
# installation would offer only the protected entry on its first start - just when an incompatibility of a PC with the protected parameters
# would show. Same command as the service, after the parameters above are on the entry. Not fatal: the first successful start writes it anyway.
%post --log=/root/tgos-ks-bootentries.log
set -u
if /usr/bin/tgos bootentries regenerate && grep -q -e "--id tgos-general-0 " /boot/grub2/custom.cfg; then
  echo "TGOS: the General (developer) mode entry is in the boot menu from the first start on"
else
  echo "TGOS: WARNING: no General mode entry yet; TGOS writes it during the first start"
fi
%end
