# Terra and Bazzite: a test version of Xwayland without the repairs of November 2026

**Status: notes, not filed; no text to paste.** For [terrapkg/packages](https://github.com/terrapkg/packages), whose package it is, or for [Bazzite](https://github.com/ublue-os/bazzite), which installs it. The maintainer decides whether and from
which account. [Terra's policy](https://docs.terrapkg.com/contributing/policies/) (read on 2026-12-22) lets nobody use an AI to write the text of an issue, a pull request or a comment: "All interactions must be your own words."
So below are facts for a person to use, not a text. The flaws are public since 2026-11-10, so nothing here needs a private report.

TGOS record: [KI-735](../known-issues.md), [D-585](../decisions.md#d-585), E-1120, [record](../../evidence/fixes/xwayland/README.md).

**Look first** whether it is repaired: `dnf --repofrompath=t,https://repos.fyralabs.com/terra45-extras --repo=t list --showduplicates terra-xorg-x11-server-Xwayland` shows `26.0.99.903-1.fc45` no more, and `rpm -q terra-xorg-x11-server-Xwayland` on
the newest Bazzite says 24.1.15, 26.1.0 or later.

## The facts

- `terra45-extras` offers two versions of `terra-xorg-x11-server-Xwayland` (read on 2026-12-29): `26.0.99.903-1.fc45`, built on 2026-10-08, and `24.1.15-1.fc45`, built on 2026-11-23.
- The branch `f45` of terrapkg/packages held 26.0.99.903 for three hours on 2026-10-08 (commit 6e7900181f, 10:55 UTC) and then went back to 24.1.13 (72e3a039b8, 13:50 UTC); since 2026-11-23 it is at 24.1.15 (4b5e900a0b). The package of those three hours stayed in the repository.
- Its number is higher, so `dnf` takes it whenever no version is named. Bazzite's `build_files/bazzite/05-valve-patches.sh` does so (`dnf5 -y swap ... terra-xorg-x11-server-Xwayland`) and then locks the package (`dnf5 versionlock add`).
  Bazzite 45.20261221 and 45.20261228 have 26.0.99.903.
- 26.0.99.903 is a release candidate. X.Org's [advisory of 2026-11-10](https://www.openwall.com/lists/oss-security/2026/11/10/13) names 24.1.15 and 26.0.99.904 as the first versions with its repairs. For Xwayland these are CVE-2026-109092, -109095, -109096 and -109903. The code of -109093 is there too, and by the source
  Xwayland's devices do not reach it; -109094 and -109904 concern 32-bit processors.
- The newest version is 26.1.0 of 2026-12-16. Terra's branch `frawhide` has it since 2026-12-17 (e8d4b62f55); its repositories did not on 2026-12-29.

## What would repair it

- **Terra:** take `26.0.99.903-1.fc45` out of `terra45-extras`, or bring 26.1.0 to Fedora 45, or raise the epoch of the 24.1 series. Only a higher number or epoch reaches somebody who has 26.0.99.903 installed; without it `dnf upgrade` never goes back.
- **Bazzite:** name the version in the `swap`, or take the newest one that Terra's branch for this Fedora has.

## What was not shown

That dnf's choice of the higher number is the reason is concluded from Bazzite's script and Terra's list; Bazzite's build logs were not read. No flaw was tried.
