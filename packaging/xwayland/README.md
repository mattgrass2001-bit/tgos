# The repaired Xwayland

Xwayland is the X server that Steam, every Proton game and all other X11 programs draw through on the desktop. The Bazzite that TGOS is built on ships a test version of it, 26.0.99.903 of October 7, 2026, without the
repairs of [X.Org's advisory of November 10, 2026](https://www.openwall.com/lists/oss-security/2026/11/10/13). This folder puts the repaired 24.1.15 in its place, as the package that the same packager, Terra, builds and signs for
Fedora 45. Why this one, and what it costs: [D-585](../../docs/decisions.md#d-585). What was seen where: [evidence/fixes/xwayland](../../evidence/fixes/xwayland/README.md).

| Part | What it does |
|---|---|
| `terra-xorg-x11-server-Xwayland-24.1.15-1.fc45.x86_64.rpm` | the package, unchanged, as Terra signed it (1.1 MB, MIT license) |
| `RPM-GPG-KEY-terra45-extras` | Terra's public key for its `terra45-extras` packages, the same file as in the base (`/etc/pki/rpm-gpg/`). Fingerprint: `b63f296c2c82faa5fc5bd3533545c10583d149ee` |
| `LICENSE.xwayland` | the license texts of Xwayland 24.1.15 (its file `COPYING`), which the package does not hold |
| `repaired.sh` | which versions have the repairs of that advisory: 24.1.15 and later, and 26.0.99.904 and later. It says nothing of [later faults](../../evidence/fixes/xwayland/README.md#newer-repairs-that-neither-has) |
| `packages.sh` | the exchange, in the image's layer of packages, before everything else of TGOS |
| `install.sh` | the check of the finished image: the build stops when `/usr/bin/Xwayland` is not the whole file of a package with the repairs, or does not start |

The package lies here, and is not fetched by the build, because Terra's repository drops the older builds of a series: 24.1.13 and 24.1.14 are gone, and after 24.1.16 a tagged version of TGOS could not be built again.

## What the build does with the next Bazzite

| The base has | The build |
|---|---|
| a version with known flaws, from Terra | exchanges it for the one here |
| a repaired version | leaves it alone and prints `packaging/xwayland: NOTE the base has a repaired Xwayland itself`. Then this folder can go, or stay with its check alone |
| a version with known flaws from another package, or from none | stops, because an exchange would have to take that package out first: look at what the base does now |

## When there is a newer one

1. What Terra has for Fedora 45, and the package:
   ```sh
   terra="dnf --repofrompath=t,https://repos.fyralabs.com/terra45-extras --repo=t"
   $terra list --showduplicates terra-xorg-x11-server-Xwayland
   $terra download --arch x86_64 terra-xorg-x11-server-Xwayland-VERSION
   ```
2. Put it here in the place of the old one, without the `0:` that `dnf` writes into the name, and bring `LICENSE.xwayland` of that version (`COPYING` in X.Org's archive). `packages.sh` takes only a file that is signed with the key above.
3. After a new advisory, raise the numbers in `repaired.sh` and in `tests/test_xwayland.py`. Then the build no longer takes an older one, neither from here nor from the base.
4. Run `PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/test_xwayland.py`, and the lab case `x11-programs-and-steam-on-the-desktop` (`lab/edge-cases.py`).

Terra builds for Fedora 45 what Fedora 45 has, and that is the 24.1 series. A repaired 26.x offers games the screen's own resolution in two setups where 24.1.15 does not, and it loses Shift and Ctrl that a program sends inside gamescope
([record](../../evidence/fixes/xwayland/README.md#what-24115-lacks)): look at both before the step to 26.

## To check the package by hand

```sh
keys=$(mktemp -d); rpmkeys --dbpath "$keys" --import packaging/xwayland/RPM-GPG-KEY-terra45-extras
rpmkeys --dbpath "$keys" --checksig packaging/xwayland/*.rpm      # says: digests signatures OK
```
