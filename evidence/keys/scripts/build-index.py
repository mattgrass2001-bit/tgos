#!/usr/bin/env python3
"""Rebuild data/wellknown-keys/ from the verified downloads recorded in evidence/keys/logs/.

Run inside tgos-lab (needs /srv/tgos-lab/keys-src):   python3 -I evidence/keys/scripts/build-index.py [--check]

For every key: the certificate is read from the PRIMARY source named by a fetch log (RESULT_DIR=...), every copy found
there must be byte-identical, every SECOND source must be byte-identical to it, and only then is it written through
tools/wellknown_keys.py add_entry(). Any disagreement aborts without touching the index. Provenance text (package
names, URLs, SHA-256, signature results) is parsed from the logs, not typed by hand. --check only verifies.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "tools"))
import wellknown_keys as wkt  # noqa: E402  (adds src/ to sys.path itself)
from cryptography import x509  # noqa: E402
from cryptography.hazmat.primitives import serialization  # noqa: E402

LOGS = REPO / "evidence" / "keys" / "logs"
OUT = REPO / "data" / "wellknown-keys"
RETRIEVED = "2026-12-02"
EPIC_URL = "https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2"


class BuildError(RuntimeError):
    pass


# --- log parsing ------------------------------------------------------------------------------------------------------

def _text(log: str) -> str:
    return (LOGS / log).read_text(encoding="utf-8", errors="replace").replace("\r", "")


def result_dir(log: str) -> Path:
    m = re.findall(r"^RESULT_DIR=(.*)$", _text(log), re.M)
    if not m:
        raise BuildError(f"{log}: no RESULT_DIR (fetch failed?)")
    return Path(m[-1])


def fetch_facts(log: str) -> dict:
    lines = _text(log).splitlines()
    f: dict = {"log": f"evidence/keys/logs/{log}", "downloads": [], "good_sigs": [], "rpm_sig": [], "package": "",
               "inrelease": {}, "rpm": "", "commit": "", "blobs": {}}
    for i, line in enumerate(lines):
        m = re.search(r"\] GET (https://\S+)$", line)
        if m and i + 1 < len(lines):
            m2 = re.search(r"-> (\S+) sha256=([0-9a-f]{64}) size=(\d+)", lines[i + 1])
            if m2:
                f["downloads"].append({"url": m[1], "file": m2[1], "sha256": m2[2], "size": int(m2[3])})
        if (m := re.search(r'Good signature from "([^"]+)"', line)) and m[1] not in f["good_sigs"]:
            f["good_sigs"].append(m[1])
        if (m := re.search(r"rpmkeys:\s+Header .*key fingerprint: ([0-9a-f]+): OK", line)) and m[1] not in f["rpm_sig"]:
            f["rpm_sig"].append(m[1])
        if m := re.search(r"\] package: (.*)$", line):
            f["package"] = m[1]
        if m := re.search(r"InRelease: ([A-Za-z-]+): (.*)$", line):
            f["inrelease"][m[1]] = m[2]
        if m := re.search(r"^\s+rpm: (.*)$", line):
            f["rpm"] = m[1]
        if m := re.search(r"resolved commit: ([0-9a-f]{40}) (\S+)", line):
            f["commit"], f["commit_date"] = m[1], m[2]
        if m := re.search(r"git blob sha1 of (\S+): ([0-9a-f]{40})", line):
            f["blobs"][m[1]] = m[2]
    return f


def package_download(f: dict) -> dict:
    pk = [d for d in f["downloads"] if d["file"].endswith((".deb", ".rpm"))]
    if not pk:
        raise BuildError(f"{f['log']}: no package download")
    return pk[-1]


def shim_summary(log: str) -> list[dict]:
    out, cur = [], None
    for line in _text(log).splitlines():
        if m := re.search(r"\] shim: (\S+) sha256=([0-9a-f]{64})", line):
            cur = {"path": m[1].split("/root", 1)[-1], "sha256": m[2], "ms2011": False, "ms2023": False, "form": "", "sbat": ""}
            out.append(cur)
            continue
        if cur is None:
            continue
        if m := re.search(r"Authenticode chain to microsoft-uefi-ca-(20\d\d): Signature verification OK", line):
            cur["ms" + m[1]] = True
        if m := re.search(r"\.vendor_cert form: (\w+)", line):
            cur["form"] = m[1]
        if m := re.search(r"sbat: (shim\.[^,]+,.*)$", line):
            cur["sbat"] = m[1]  # last shim.<vendor> line = the most specific one (e.g. shim.fedora after shim.rh)
    return out


# --- certificate collection -------------------------------------------------------------------------------------------

def load_any(p: Path) -> x509.Certificate:
    data = p.read_bytes()
    return x509.load_pem_x509_certificate(data) if b"-----BEGIN" in data else x509.load_der_x509_certificate(data)


def der(c: x509.Certificate) -> bytes:
    return c.public_bytes(serialization.Encoding.DER)


def cn_of(c: x509.Certificate) -> str:
    a = c.subject.get_attributes_for_oid(x509.NameOID.COMMON_NAME)
    return a[0].value if a else ""


def from_shims(log: str, cn: str) -> tuple[x509.Certificate, int]:
    """The vendor certificate with CN=cn from every shim inspected under RESULT_DIR/vendor-certs (must all agree)."""
    root = result_dir(log) / "vendor-certs"
    found = [load_any(p) for p in sorted(root.rglob("*.der")) if "vendor_dbx" not in p.parts and cn_of(load_any(p)) == cn]
    if not found:
        raise BuildError(f"{log}: no vendor certificate with CN={cn!r} under {root}")
    if len({der(c) for c in found}) != 1:
        raise BuildError(f"{log}: shims disagree about the {cn!r} certificate")
    return found[0], len(found)


def from_file(log: str, rel: str) -> x509.Certificate:
    return load_any(result_dir(log) / rel)


def same(a: x509.Certificate, b: x509.Certificate, what: str) -> None:
    if der(a) != der(b):
        raise BuildError(f"{what}: certificate differs from the primary source "
                         f"({hashlib.sha256(der(b)).hexdigest()} != {hashlib.sha256(der(a)).hexdigest()})")


# --- provenance text --------------------------------------------------------------------------------------------------

def _n(k: int) -> str:
    return f"{k} distinct shim binar{'y' if k == 1 else 'ies'}"


def deb_provenance(label: str, log: str, inspect_log: str) -> dict:
    f, shims = fetch_facts(log), shim_summary(inspect_log)
    pkg = package_download(f)
    ms = sorted({k for s in shims for k in ("ms2011", "ms2023") if s[k]})
    return {"what": f"{label}: {f['package'].split(' from ')[0]}",
            "detail": (f"InRelease ({f['inrelease'].get('Suite', '')} {f['inrelease'].get('Version', '')}, {f['inrelease'].get('Date', '')}) "
                       f"OpenPGP-verified with gpgv: {'; '.join('Good signature from ' + s for s in f['good_sigs'])}. "
                       f"Packages.xz digest from InRelease OK, .deb digest from Packages OK "
                       f"(.deb sha256 {pkg['sha256']}, {pkg['size']} bytes). {_n(len(shims))} in the package, "
                       f"every one embeds this certificate ({', '.join(sorted({s['form'] for s in shims}))}); Microsoft-signed ones verify "
                       f"with sbverify under {' and '.join(x.replace('ms', 'Microsoft UEFI CA ') for x in ms) or 'none'}; "
                       f"SBAT {shims[0]['sbat'] if shims else ''}. Logs: {f['log']}, evidence/keys/logs/{inspect_log}."),
            "urls": [pkg["url"]] + [d["url"] for d in f["downloads"] if d["url"].endswith("/InRelease")],
            "package_sha256": pkg["sha256"]}


def rpm_provenance(label: str, log: str, inspect_log: str) -> dict:
    f, shims = fetch_facts(log), shim_summary(inspect_log)
    pkg = package_download(f)
    ms = sorted({k for s in shims for k in ("ms2011", "ms2023") if s[k]})
    repomd = ("repomd.xml OpenPGP-verified (" + "; ".join("Good signature from " + s for s in f["good_sigs"]) + ")"
              if f["good_sigs"] else "repository publishes no repomd.xml signature (HTTPS only)")
    return {"what": f"{label}: {f['package'].split(' RPM')[0]}",
            "detail": (f"{repomd}; primary.xml digest OK; package digest from primary.xml OK (sha256 {pkg['sha256']}, "
                       f"{pkg['size']} bytes); RPM header OpenPGP signature OK with key fingerprint {', '.join(f['rpm_sig'])} "
                       f"(cross-checked against the distribution's website: evidence/keys/logs/signing-keys-crosscheck.log). "
                       f"{f['rpm']}. {_n(len(shims))}, every one embeds this certificate "
                       f"({', '.join(sorted({s['form'] for s in shims}))}); Microsoft-signed ones verify with sbverify under "
                       f"{' and '.join(x.replace('ms', 'Microsoft UEFI CA ') for x in ms) or 'none'}; SBAT {shims[0]['sbat'] if shims else ''}. "
                       f"Logs: {f['log']}, evidence/keys/logs/{inspect_log}."),
            "urls": [pkg["url"]],
            "package_sha256": pkg["sha256"]}


def github_second(label: str, log: str, path: str) -> tuple[str, str]:
    f = fetch_facts(log)
    m = re.search(r"repository https://github.com/(\S+) ref=(\S+)", _text(log))
    repo, ref = m[1], m[2]
    url = f"https://github.com/{repo}/blob/{f['commit']}/{path}"
    return (f"{label}: github.com/{repo} @ {ref.replace('%2B', '+')} (commit {f['commit'][:12]}, {f.get('commit_date', '')}) "
            f"{path} (git blob {f['blobs'].get(path, '?')}) -- byte-identical. Log: {f['log']}", url)


def url_second(label: str, log: str) -> tuple[str, list[str]]:
    f = fetch_facts(log)
    return (f"{label}: " + ", ".join(f"{d['url']} (sha256 {d['sha256']})" for d in f["downloads"]) +
            f" -- byte-identical. Log: {f['log']}", [d["url"] for d in f["downloads"]])


# --- the keys ---------------------------------------------------------------------------------------------------------

LEAF_NOTE = ("Leaf signing certificates under this CA are deliberately not listed: shim measures the vendor CA it "
             "matched (as a MokListRT/vendor_db/Shim authority) into PCR 7, not the leaf that signed GRUB or the kernel "
             "(observed: evidence/E-005, DEVELOPMENT.md E-007).")


def build_keys() -> list[dict]:
    keys: list[dict] = []

    def add(**kw):
        keys.append(kw)

    # 1. Canonical -----------------------------------------------------------------------------------------------------
    c, n = from_shims("ubuntu-resolute-shim-signed.log", "Canonical Ltd. Master Certificate Authority")
    for lg in ("ubuntu-stonking-shim-signed.log", "ubuntu-noble-shim-signed.log"):
        same(c, from_shims(lg, "Canonical Ltd. Master Certificate Authority")[0], lg)
    s2, u2 = github_second("Canonical shim-review submission (rhboot/shim-review#298)", "second-canonical-shim-review.log", "canonical-uefi-ca.der")
    same(c, from_file("second-canonical-shim-review.log", "canonical-uefi-ca.der"), "canonical second source")
    p1 = deb_provenance("Ubuntu 26.04 LTS 'resolute' (archive.ubuntu.com)", "ubuntu-resolute-shim-signed.log", "ubuntu-resolute-shim-inspect.log")
    add(cert=c, id="canonical-master-ca", name="Canonical Ltd. Master Certificate Authority", owner="Canonical Ltd. Master Certificate Authority",
        vendor="Canonical Ltd. (Ubuntu)", roles=["shim-vendor"],
        source="Vendor certificate embedded in Ubuntu's Microsoft-signed shim (shim-signed 1.59+15.8-0ubuntu2, Ubuntu 26.04/26.10; same CA in 24.04 shim-signed 1.58+15.8-0ubuntu1).",
        source_urls=p1["urls"] + [u2], second_source=[s2],
        provenance=[p1,
                    deb_provenance("Ubuntu 26.10 'stonking' (identical .deb)", "ubuntu-stonking-shim-signed.log", "ubuntu-stonking-shim-inspect.log"),
                    deb_provenance("Ubuntu 24.04 LTS 'noble'", "ubuntu-noble-shim-signed.log", "ubuntu-noble-shim-inspect.log")],
        notes=[LEAF_NOTE,
               "The Ubuntu shims' vendor_dbx revokes Canonical's earlier signing leaves: 'Canonical Ltd. Secure Boot Signing' "
               "(2012), (2017), (ESM 2018), (2019), (Ubuntu Core 2019), (2021 v1), (2021 v2), (2021 v3); the current signer seen "
               "on shimx64.efi.dualsigned is 'Canonical Ltd. Secure Boot Signing (2022 v1)', also under this CA.",
               "Ubuntu 24.04/26.04/26.10 shims (15.8) are signed by Microsoft UEFI CA 2011 only, not by Microsoft UEFI CA 2023.",
               f"Seen in all {n} shim binaries of the 26.04 package."])

    # 2. Fedora --------------------------------------------------------------------------------------------------------
    c, n = from_shims("fedora-45-shim-x64.log", "fedoraca")
    s2a, u2a = url_second("Fedora dist-git rpms/shim-unsigned-x64 (rawhide and f45 branches)", "second-fedora-dist-git.log")
    for p in sorted(result_dir("second-fedora-dist-git.log").glob("*.cer")):
        same(c, load_any(p), f"fedora dist-git {p.name}")
    p1 = rpm_provenance("Fedora 45 (dl.fedoraproject.org releases/45/Everything)", "fedora-45-shim-x64.log", "fedora-45-shim-x64-inspect.log")
    add(cert=c, id="fedora-secure-boot-ca-20200709", name="Fedora Secure Boot CA (20200709)", owner="Fedora Secure Boot CA",
        vendor="Fedora Project / Red Hat (Fedora and derivatives incl. Universal Blue images)", roles=["shim-vendor"],
        source="Vendor certificate embedded in Fedora 45's Microsoft-signed shim-x64-16.1-7; the pinned Bazzite image carries the byte-identical shimx64.efi.",
        source_urls=p1["urls"] + u2a,
        second_source=[s2a,
                       "Measured: PCR 7 EV_EFI_VARIABLE_AUTHORITY 'MokListRT' that verified GRUB and the kernel in the genuine TCG log of the "
                       "Fedora 45 Cloud VM (tests/vectors/fc45-generic/eventlog.bin; VIRTUAL platform). Log: evidence/keys/logs/fc45-eventlog-pcr7-certs.log",
                       "Bazzite 45.20261125 image (digest b0c3d992...) /usr/lib/efi/shim/16.1-7/EFI/fedora/shimx64.efi sha256 "
                       "351e131d3c4a636704e9cae7d1296baf8a05beca9922cfebbfa48933c9bf1ad3 == Fedora package file. Log: evidence/keys/logs/ublue-bazzite.log"],
        provenance=[p1],
        notes=[LEAF_NOTE,
               "Measured as a 'MokListRT' authority (shim mirrors its vendor certificate into MokListRT), not as 'Shim'.",
               "Fedora's 2012 CA ('CN=Fedora Secure Boot CA', expired 2022-12-05) is not embedded in any current Fedora shim; see 'excluded'."])

    # 3. Universal Blue ------------------------------------------------------------------------------------------------
    ub = result_dir("ublue-bazzite.log")
    c = load_any(ub / "akmods-ublue.der")
    for lg, rel in (("second-ublue-akmods-main.log", "certs_public_key.der"),
                    ("second-ublue-akmods-main.log", "certs_production_KSIGN_20240711.der"),
                    ("second-ublue-kernel-cache.log", "certs_public_key.der")):
        same(c, from_file(lg, rel), f"{lg}:{rel}")
    s2a, u2a = github_second("Universal Blue akmods repository", "second-ublue-akmods-main.log", "certs/production/KSIGN_20240711.der")
    s2b, u2b = github_second("Universal Blue akmods repository", "second-ublue-akmods-main.log", "certs/public_key.der")
    s2c, u2c = github_second("Universal Blue kernel-cache repository (archived)", "second-ublue-kernel-cache.log", "certs/public_key.der")
    ubt = _text("ublue-bazzite.log")
    kern = re.search(r"kernel (\S+) vmlinuz sha256=([0-9a-f]{64})", ubt)
    mods = re.findall(r"^\s+(\d+) (.+?)\|([0-9A-F]+)$", ubt, re.M)
    add(cert=c, id="universal-blue-ksign-20240711", name="Universal Blue kernel/akmods signing key (KSIGN_20240711, CN=ublue kernel)",
        owner="Universal Blue", vendor="Universal Blue (Bazzite and the other Universal Blue images)", roles=["mok", "kernel-signer", "module-signer"],
        source="/etc/pki/akmods/certs/akmods-ublue.der from ghcr.io/ublue-os/bazzite@sha256:b0c3d9928a0214c65283747ab9d92f8165ba71a80a8920a6398e9b0d77e6cf1d "
               "(Bazzite 45.20261125; owned by rpm ublue-os-akmods-addons-0.8-1.fc45), read with podman run --entrypoint cat.",
        source_urls=["https://ghcr.io/v2/ublue-os/bazzite/manifests/sha256:b0c3d9928a0214c65283747ab9d92f8165ba71a80a8920a6398e9b0d77e6cf1d", u2a, u2b, u2c], second_source=[s2a, s2b, s2c],
        provenance=[{"what": "Pinned Bazzite image (D-002)",
                     "detail": (f"podman run --rm --network=none --entrypoint cat <image> /etc/pki/akmods/certs/akmods-ublue.der; identical copy at "
                                f"/usr/share/ublue-os/etc/pki/akmods/certs/akmods-ublue.der. The image's kernel {kern[1] if kern else '?'} "
                                f"(vmlinuz sha256 {kern[2] if kern else '?'}) carries one Authenticode signature by 'CN=ublue kernel' that "
                                f"verifies against this certificate (sbverify OK) and not against the Fedora or Microsoft CAs. Module signers over all "
                                f"modules: " + "; ".join(f"{a} x {b} (sig_key {k})" for a, b, k in mods) +
                                " -- every out-of-tree module (xone, openrazer, v4l2loopback, ...) is signed by this key, whose serial is the sig_key. "
                                "Log: evidence/keys/logs/ublue-bazzite.log"),
                     "urls": ["https://ghcr.io/v2/ublue-os/bazzite/manifests/sha256:b0c3d9928a0214c65283747ab9d92f8165ba71a80a8920a6398e9b0d77e6cf1d"]}],
        leaf_authority_reason=("self-signed signing certificate (no CA flag) that users enrol as a MOK; it verifies Bazzite's kernel "
                               "directly, so it is the MokListRT authority in PCR 7 and an entry of MokList in PCR 14."),
        notes=["The file is named akmods-ublue.der but its subject is 'CN=ublue kernel, OU=kernel signing, O=Universal Blue'; "
               "Universal Blue replaced its 2023 'ublue akmods' key with this one on 2024-07-19 (ublue-os/akmods commit 20fce9fe, "
               "'Enable Dual Signing for akmods'; history in evidence/keys/logs/second-ublue-akmods-history.log). The old key is listed under 'excluded'.",
               "SPKI pin d4a2d02f646009ad6e2ea837db17c54f7d5923146922752380896122314459f9 = the key named in DEVELOPMENT.md D-002.",
               "Valid until 2124; Universal Blue keys are MOKs over Fedora's shim, not shim vendor certificates."])

    # 4. Debian --------------------------------------------------------------------------------------------------------
    c, n = from_shims("debian-trixie-shim-signed.log", "Debian Secure Boot CA")
    same(c, from_shims("debian-bookworm-shim-signed.log", "Debian Secure Boot CA")[0], "debian bookworm shim")
    same(c, from_file("second-debian-shim-review.log", "debian-uefi-ca.der"), "debian second source")
    s2, u2 = github_second("Debian shim-review submission for trixie (rhboot/shim-review#536)", "second-debian-shim-review.log", "debian-uefi-ca.der")
    p1 = deb_provenance("Debian 13 'trixie' (deb.debian.org)", "debian-trixie-shim-signed.log", "debian-trixie-shim-inspect.log")
    add(cert=c, id="debian-secure-boot-ca", name="Debian Secure Boot CA", owner="Debian Secure Boot CA",
        vendor="Debian", roles=["shim-vendor"],
        source="Vendor certificate embedded in Debian's Microsoft-signed shim (shim-signed 1.51~1+deb13u1+16.1-2~deb13u1 in trixie; identical in bookworm 1.51~1+deb12u1+16.1-2~deb12u1).",
        source_urls=p1["urls"] + [u2], second_source=[s2],
        provenance=[p1, deb_provenance("Debian 12 'bookworm' (deb.debian.org)", "debian-bookworm-shim-signed.log", "debian-bookworm-shim-inspect.log")],
        notes=[LEAF_NOTE + " Debian signs each component (linux, grub2, shim helpers, fwupd) with its own 'Debian Secure Boot Signer' leaf under this CA.",
               "Debian's archive keys were taken from Fedora's signed debian-keyring package and confirmed against ftp-master.debian.org (signing-keys-crosscheck.log)."])

    # 5. openSUSE ------------------------------------------------------------------------------------------------------
    c, n = from_shims("opensuse-tumbleweed-shim.log", "openSUSE Secure Boot CA")
    same(c, from_file("opensuse-tumbleweed-shim.log", "root/usr/share/efi/x86_64/shim-opensuse.der"), "tumbleweed shim-opensuse.der")
    for lg in ("second-opensuse-shim-review.log", "second-suse-shim-review.log"):
        same(c, from_file(lg, "shim_openSUSE-UEFI-CA-Certificate.crt"), f"{lg} openSUSE CA")
    s2, u2 = github_second("SUSE's shim-review submission (rhboot/shim-review#487)", "second-opensuse-shim-review.log", "shim/openSUSE-UEFI-CA-Certificate.crt")
    p1 = rpm_provenance("openSUSE Tumbleweed (download.opensuse.org)", "opensuse-tumbleweed-shim.log", "opensuse-tumbleweed-shim-inspect.log")
    add(cert=c, id="opensuse-secure-boot-ca", name="openSUSE Secure Boot CA", owner="openSUSE Secure Boot CA",
        vendor="openSUSE Project (Tumbleweed)", roles=["shim-vendor"],
        source="Vendor certificate embedded in openSUSE Tumbleweed's Microsoft-signed shim-opensuse.efi (shim-16.1-4.2); the package also ships it as /usr/share/efi/x86_64/shim-opensuse.der (identical).",
        source_urls=p1["urls"] + [u2], second_source=[s2], provenance=[p1],
        notes=[LEAF_NOTE,
               "One CA generation since 2013 (valid to 2035-07-22); the generations are the 'openSUSE Secure Boot Signkey' leaves. The "
               "Tumbleweed shim's vendor_dbx holds six revoked Signkey certificates (four distinct keys); SUSE's shim-review repository "
               "carries the identical six certificates as revoked-openSUSE-UEFI-SIGN-Certificate-<date> files (2013-01 .. 2022-06; "
               "log evidence/keys/logs/second-opensuse-revoked-signkeys.log).",
               "openSUSE Leap 16.0 and 15.6 ship SUSE's SLE shim (shim.sle SBAT, RPMs signed by SUSE) and are therefore verified by the SUSE Linux Enterprise CA, not this one."])

    # 6. SUSE Linux Enterprise -----------------------------------------------------------------------------------------
    c, n = from_shims("opensuse-leap-16.0-shim.log", "SUSE Linux Enterprise Secure Boot CA")
    same(c, from_shims("opensuse-leap-15.6-shim.log", "SUSE Linux Enterprise Secure Boot CA")[0], "SLE 15 shim (Leap 15.6)")
    same(c, from_file("opensuse-leap-16.0-shim.log", "root/usr/share/efi/x86_64/shim-sles.der"), "SLE 16 shim-sles.der")
    for lg in ("second-suse-shim-review.log", "second-opensuse-shim-review.log"):
        same(c, from_file(lg, "shim_SLES-UEFI-CA-Certificate.crt"), f"{lg} SLES CA")
    s2, u2 = github_second("SUSE's shim-review submission for SLE (rhboot/shim-review#489)", "second-suse-shim-review.log", "shim/SLES-UEFI-CA-Certificate.crt")
    p1 = rpm_provenance("SUSE Linux Enterprise 16 shim as redistributed in openSUSE Leap 16.0 (download.opensuse.org)", "opensuse-leap-16.0-shim.log", "opensuse-leap-16.0-shim-inspect.log")
    p2 = rpm_provenance("SUSE Linux Enterprise 15 shim as redistributed in openSUSE Leap 15.6 (download.opensuse.org)", "opensuse-leap-15.6-shim.log", "opensuse-leap-15.6-shim-inspect.log")
    add(cert=c, id="suse-sle-secure-boot-ca", name="SUSE Linux Enterprise Secure Boot CA", owner="SUSE Linux Enterprise Secure Boot CA",
        vendor="SUSE (SUSE Linux Enterprise 15 and 16; also openSUSE Leap 15.6 and 16.0, which ship SUSE's shim)", roles=["shim-vendor"],
        source="Vendor certificate embedded in SUSE's Microsoft-signed shim-sles.efi: SLE 16 shim-16.1-160000.3.1 (RPM signed by 'SUSE 16 Package Signing Key') "
               "and SLE 15 shim-15.8-150300.4.20.2 (RPM signed by 'SUSE Package Signing Key'), both as redistributed unchanged in openSUSE Leap.",
        source_urls=p1["urls"] + p2["urls"] + [u2], second_source=[s2], provenance=[p1, p2],
        notes=[LEAF_NOTE,
               "SUSE's public SLE-BCI repositories (updates.suse.com, 15-SP7 and 16.0) do not carry shim, and the full SLE repositories need a subscription; "
               "the SUSE-built, SUSE-signed binary RPMs that openSUSE Leap redistributes were used instead (vendor 'SUSE LLC').",
               "One CA generation since 2013 (valid to 2035-03-14); the SLE 16 shim's vendor_dbx revokes older 'SUSE Linux Enterprise Secure Boot Signkey' leaves.",
               "The SLE 15 shim (15.8) is signed by Microsoft UEFI CA 2011 only; the SLE 16 shim (16.1) by both 2011 and 2023."])

    # 7. Rocky ---------------------------------------------------------------------------------------------------------
    c, n = from_shims("rocky-10-shim-x64.log", "Rocky Linux Secure Boot Root CA")
    for lg in ("rocky-9-shim-x64.log", "rocky-8-shim-x64.log"):
        same(c, from_shims(lg, "Rocky Linux Secure Boot Root CA")[0], lg)
    same(c, from_file("second-rocky-shim-review.log", "rocky-root-ca.der"), "rocky second source")
    s2, u2 = github_second("Rocky Linux shim-review repository (rocky-linux/shim-review, NX submission)", "second-rocky-shim-review.log", "rocky-root-ca.der")
    p1 = rpm_provenance("Rocky Linux 10 BaseOS (dl.rockylinux.org)", "rocky-10-shim-x64.log", "rocky-10-shim-x64-inspect.log")
    add(cert=c, id="rocky-secure-boot-root-ca", name="Rocky Linux Secure Boot Root CA", owner="Rocky Linux Secure Boot Root CA",
        vendor="Rocky Enterprise Software Foundation (Rocky Linux 8/9/10)", roles=["shim-vendor"],
        source="Vendor certificate embedded in Rocky Linux's Microsoft-signed shim-x64 (16.1-2.el10; identical in 16.1-2.el9 and 16.1-3.el8).",
        source_urls=p1["urls"] + [u2], second_source=[s2],
        provenance=[p1, rpm_provenance("Rocky Linux 9 BaseOS", "rocky-9-shim-x64.log", "rocky-9-shim-x64-inspect.log"),
                    rpm_provenance("Rocky Linux 8 BaseOS", "rocky-8-shim-x64.log", "rocky-8-shim-x64-inspect.log")],
        notes=[LEAF_NOTE,
               "The packages also contain shimx64-rocky.efi, a copy signed by Rocky's own 'Rocky Linux Shim Signing Cert 101' instead of Microsoft "
               "(same embedded vendor certificate); it only boots on machines that trust Rocky's CA in db.",
               "Valid until 2031-06-18."])

    # 8. Microsoft UEFI CA 2011 / 2023 / Option ROM 2023 ---------------------------------------------------------------
    msdir = result_dir("microsoft-pkiops.log")
    gh = result_dir("second-microsoft-secureboot_objects.log")
    ms_files = {"2011": ("1-MicCorUEFCA2011_2011-06-27.crt", "PreSignedObjects_DB_Certificates_MicCorUEFCA2011_2011-06-27.der"),
                "2023": ("2-microsoft_20uefi_20ca_202023.crt", "PreSignedObjects_DB_Certificates_microsoft%20uefi%20ca%202023.der"),
                "orom": ("3-microsoft_20option_20rom_20uefi_20ca_202023.crt", "PreSignedObjects_DB_Certificates_microsoft%20option%20rom%20uefi%20ca%202023.der")}
    ms = {}
    for k, (a, b) in ms_files.items():
        ms[k] = load_any(msdir / a)
        same(ms[k], load_any(gh / b), f"microsoft {k} secureboot_objects")
    mf = fetch_facts("microsoft-pkiops.log")
    mg = fetch_facts("second-microsoft-secureboot_objects.log")
    ovmf_spkis = set(re.findall(r"spki-sha256: ([0-9a-f]{64})", _text("fc45-eventlog-pcr7-certs.log")))
    for k, c in ms.items():
        if wkt.spki_sha256(c) not in ovmf_spkis:
            raise BuildError(f"microsoft {k}: not in the OVMF db measured into PCR 7")

    def ms_prov(k: str) -> tuple[dict, str]:
        d = next(x for x in mf["downloads"] if x["file"] == ms_files[k][0])
        g = next(x for x in mg["downloads"] if x["file"] == ms_files[k][1])
        return ({"what": "Microsoft PKI repository (target of the go.microsoft.com fwlink Microsoft documents for this CA)",
                 "detail": f"{d['url']} (sha256 {d['sha256']}, {d['size']} bytes). Log: {mf['log']}", "urls": [d["url"]]},
                f"microsoft/secureboot_objects @ commit {mg['commit'][:12]} ({mg.get('commit_date', '')}): {g['url']} -- byte-identical. Log: {mg['log']}")

    pr, s2 = ms_prov("2011")
    add(cert=ms["2011"], id="microsoft-uefi-ca-2011", name="Microsoft Corporation UEFI CA 2011", owner="Microsoft UEFI CA",
        vendor="Microsoft Corporation (third-party UEFI CA)", roles=["db"],
        source="Microsoft PKI repository https://www.microsoft.com/pkiops/certs/MicCorUEFCA2011_2011-06-27.crt (fwlink 321194).",
        source_urls=pr["urls"] + ["https://go.microsoft.com/fwlink/p/?linkid=321194"],
        second_source=[s2, "Measured: entry of the OVMF (edk2-ovmf-20261117) db and the PCR 7 'db' authority that verified shim in "
                           "tests/vectors/fc45-generic/eventlog.bin (VIRTUAL platform). Log: evidence/keys/logs/fc45-eventlog-pcr7-certs.log",
                       "Every distribution shim inspected here that carries a Microsoft signature (except Ubuntu's unsigned builds) verifies under it (sbverify)."],
        provenance=[pr],
        notes=["Issued by 'Microsoft Corporation Third Party Marketplace Root'. Its signing validity ended 2026-06-27 (Microsoft KB "
               "'Windows Secure Boot certificate expiration and CA updates'); UEFI image verification does not check expiry, so binaries "
               "signed under it keep booting and it keeps appearing as the PCR 7 'db' authority."])
    pr, s2 = ms_prov("2023")
    add(cert=ms["2023"], id="microsoft-uefi-ca-2023", name="Microsoft UEFI CA 2023", owner="Microsoft UEFI CA",
        epic_entry="Microsoft UEFI CA (2023 successor; inclusion pending Epic confirmation)", pending_epic_confirmation=True,
        vendor="Microsoft Corporation (third-party UEFI CA, successor of the 2011 CA)", roles=["db"],
        source="Microsoft PKI repository https://www.microsoft.com/pkiops/certs/microsoft%20uefi%20ca%202023.crt (fwlink 2239872).",
        source_urls=pr["urls"] + ["https://go.microsoft.com/fwlink/?linkid=2239872"],
        second_source=[s2, "Measured: entry of the OVMF (edk2-ovmf-20261117) db in tests/vectors/fc45-generic/eventlog.bin (VIRTUAL platform). "
                           "Log: evidence/keys/logs/fc45-eventlog-pcr7-certs.log",
                       "Second Authenticode signature of the current Fedora, Debian, openSUSE, SLE 16, Rocky and AlmaLinux shims verifies under it (sbverify)."],
        provenance=[pr],
        notes=["Epic's list says only 'Microsoft UEFI CA'. TGOS counts the 2023 successor as well-known because shims signed after the 2011 CA "
               "expired chain only to it, but Epic has NOT confirmed this; keep pending_epic_confirmation until it does (research/R1, open question 8).",
               "Issued by 'Microsoft RSA Devices Root CA 2021'."])
    pr, s2 = ms_prov("orom")
    add(cert=ms["orom"], id="microsoft-option-rom-uefi-ca-2023", name="Microsoft Option ROM UEFI CA 2023", epic_listed=False,
        vendor="Microsoft Corporation (option ROM signing CA)", roles=["db", "option-rom"],
        source="Microsoft PKI repository https://www.microsoft.com/pkiops/certs/microsoft%20option%20rom%20uefi%20ca%202023.crt (fwlink 2284009).",
        source_urls=pr["urls"] + ["https://go.microsoft.com/fwlink/?linkid=2284009"],
        second_source=[s2, "Measured: entry of the OVMF (edk2-ovmf-20261117) db in tests/vectors/fc45-generic/eventlog.bin (VIRTUAL platform)."],
        provenance=[pr],
        notes=["NOT on Epic's list: recognised so reports can name it, but NOT counted as well-known. It appears in PCR 7 only when firmware "
               "verifies an option ROM (e.g. a GPU GOP driver) signed under it; whether Epic accepts that is open (research/R1, open question 8)."])

    # 9. AlmaLinux -----------------------------------------------------------------------------------------------------
    c, n = from_shims("almalinux-10-shim-x64.log", "AlmaLinux Secure Boot CA")
    for lg in ("almalinux-9-shim-x64.log", "almalinux-8-shim-x64.log"):
        same(c, from_shims(lg, "AlmaLinux Secure Boot CA")[0], lg)
    same(c, from_file("second-almalinux-shim-review.log", "almalinux-sb-cert-3.der"), "almalinux second source")
    s2, u2 = github_second("AlmaLinux shim-review submission (rhboot/shim-review#560)", "second-almalinux-shim-review.log", "almalinux-sb-cert-3.der")
    grub = []
    for v in ("10", "9", "8"):
        t = _text(f"almalinux-{v}-grub2-efi-x64.log")
        pk = re.search(r"\] package: (grub2-efi-x64 \S+)", t)
        ok = "grubx64.efi verifies against vendor_db cert AlmaLinux_Secure_Boot_CA" in t
        ev = re.findall(r"grubx64.efi verifies against vendor_db cert AlmaLinux_OS_Foundation", t)
        grub.append(f"AlmaLinux {v} {pk[1] if pk else '?'}: grubx64.efi verifies against this CA={ok}, against the EV certificates={bool(ev)}")
    p1 = rpm_provenance("AlmaLinux 10 BaseOS (repo.almalinux.org)", "almalinux-10-shim-x64.log", "almalinux-10-shim-x64-inspect.log")
    add(cert=c, id="almalinux-secure-boot-ca", name="AlmaLinux Secure Boot CA", owner="AlmaLinux Secure Boot CA",
        vendor="AlmaLinux OS Foundation (AlmaLinux 8/9/10)", roles=["shim-vendor"],
        source="Third entry of the vendor_db embedded in AlmaLinux's Microsoft-signed shim-x64 (16.1-4.el10.alma.1; identical in 16.1-7.el9.alma.1 and 16.1-2.el8.alma.1).",
        source_urls=p1["urls"] + [u2], second_source=[s2, "Current boot loaders chain to it: " + "; ".join(grub) +
                                                       ". Logs: evidence/keys/logs/almalinux-{10,9,8}-grub2-efi-x64.log"],
        provenance=[p1, rpm_provenance("AlmaLinux 9 BaseOS", "almalinux-9-shim-x64.log", "almalinux-9-shim-x64-inspect.log"),
                    rpm_provenance("AlmaLinux 8 BaseOS", "almalinux-8-shim-x64.log", "almalinux-8-shim-x64-inspect.log")],
        notes=[LEAF_NOTE,
               "AlmaLinux uses a vendor_db (EFI_SIGNATURE_LIST) instead of a single vendor_cert; this entry's owner GUID there is "
               "50413300-1ac7-49da-b755-bb0d93e634b6. The two other vendor_db entries are expired EV code-signing leaves (see 'excluded').",
               "Valid until 2034-03-14."])
    return keys


def build_excluded() -> list[dict]:
    out = []

    def cert_x(c: x509.Certificate, reason: str, source: str) -> dict:
        return {"subject": c.subject.rfc4514_string(), "issuer": c.issuer.rfc4514_string(),
                "spki_sha256": wkt.spki_sha256(c), "cert_sha256": hashlib.sha256(der(c)).hexdigest(),
                "not_before": f"{c.not_valid_before_utc:%Y-%m-%d}", "not_after": f"{c.not_valid_after_utc:%Y-%m-%d}",
                "reason": reason, "source": source}

    c = load_any(next(result_dir("fedora-2012-ca-dist-git-f27.log").glob("*fedora-ca.cer")))
    out.append(cert_x(c, "Fedora's pre-2020 shim vendor certificate (no CA flag, expired 2022-12-05). Not embedded in any current Fedora shim "
                         "(Fedora 45 shim-x64-16.1-7 embeds only fedoraca 20200709) and shims that embedded it are revoked by SBAT, so it cannot "
                         "be a PCR 7 authority of a current boot.",
                      "https://src.fedoraproject.org/rpms/shim/raw/f27/f/fedora-ca.cer (log evidence/keys/logs/fedora-2012-ca-dist-git-f27.log)"))
    c = from_file("second-ublue-akmods-2023.log", "certs_public_key.der")
    same(c, from_file("second-ublue-kernel-cache.log", "certs_public_key_2.der"), "old ublue akmods key")
    out.append(cert_x(c, "Universal Blue's 2023 'ublue akmods' self-signed signing certificate, replaced by KSIGN_20240711 on 2024-07-19. "
                         "Neither the kernel nor any of the modules in the pinned Bazzite image is signed with it and the image does not ship it, "
                         "so it is not a PCR 7 authority today (leaf certificates are only listed when they are). A system that still has it "
                         "enrolled as a MOK fails SB-3 (remove it with mokutil --delete). Epic has not said which Universal Blue certificates it accepted.",
                      "github.com/ublue-os/akmods @ 1fb299e9 certs/public_key.der == github.com/ublue-os/kernel-cache certs/public_key_2.der "
                      "(logs second-ublue-akmods-2023.log, second-ublue-kernel-cache.log, second-ublue-akmods-history.log)"))
    c = from_file("second-ublue-akmods-2023-03.log", "certs_public_key.der")
    out.append(cert_x(c, "Universal Blue's first akmods certificate (an akmods auto-generated 'CN=fedora-...' self-signed key), published "
                         "2023-03-23 and replaced 2023-05-28. Not shipped or used by current images; same treatment as the 2023 key.",
                      "github.com/ublue-os/akmods @ 4e1267c2 certs/public_key.der (logs second-ublue-akmods-2023-03.log, second-ublue-akmods-history.log)"))
    root = result_dir("almalinux-10-shim-x64.log") / "vendor-certs"
    seen = set()
    for p in sorted(root.rglob("*.der")):
        c = load_any(p)
        if cn_of(c) == "AlmaLinux OS Foundation" and der(c) not in seen:
            seen.add(der(c))
            out.append(cert_x(c, "Expired EV code-signing leaf (issued by a public code-signing CA) kept in AlmaLinux's shim vendor_db for binaries "
                                 "signed 2022-2024. The current grubx64.efi of AlmaLinux 8, 9 and 10 verifies only against 'AlmaLinux Secure Boot CA', "
                                 "so it is not a PCR 7 authority for current packages; Epic names only the CA.",
                              "vendor_db of AlmaLinux shim-x64 16.1 (logs almalinux-*-shim-x64-inspect.log, almalinux-*-grub2-efi-x64.log)"))
    out += [
        {"subject": "Distribution signing leaves under the listed CAs (Canonical 'Secure Boot Signing (20xx)', Debian 'Secure Boot Signer', "
                    "Fedora 'Secure Boot Signer', openSUSE/SUSE 'Secure Boot Signkey', Rocky 'Shim Signing Cert 101', AlmaLinux 'Secure Boot Signing')",
         "reason": "They chain to a listed vendor CA; shim measures the CA, not the leaf, as the PCR 7 authority. Several are revoked in the shims' vendor_dbx.",
         "source": "inspect logs in evidence/keys/logs (vendor_dbx sections)"},
        {"subject": "Microsoft Windows Production PCA 2011; Windows UEFI CA 2023",
         "reason": "In db, but they sign Windows boot components only; not named by Epic. They appear in PCR 7 only when Windows Boot Manager is loaded.",
         "source": "OVMF db listing, evidence/keys/logs/fc45-eventlog-pcr7-certs.log"},
        {"subject": "Red Hat Enterprise Linux / CentOS Secure Boot CAs; CachyOS EAC CA; other distributions",
         "reason": "Not on Epic's published list (research/R1-eac-linux-v2.md section 4.8); not collected.", "source": EPIC_URL},
    ]
    return out


EPIC_OWNERS = ["Canonical Ltd. Master Certificate Authority", "Fedora Secure Boot CA", "Universal Blue", "Debian Secure Boot CA",
               "openSUSE Secure Boot CA", "SUSE Linux Enterprise Secure Boot CA", "Rocky Linux Secure Boot Root CA",
               "Microsoft UEFI CA", "AlmaLinux Secure Boot CA"]

HEADER = {
    "format": "tgos-wellknown-keys/1",
    "updated": RETRIEVED,
    "epic_list": {
        "source": EPIC_URL, "announced": "2026-10-14", "checked": "2026-12-01", "owners": EPIC_OWNERS,
        "note": ("Epic publishes owner names only -- no certificates or fingerprints -- and has not open-sourced the list "
                 "(research/R1-eac-linux-v2.md). Each owner is mapped to the certificate(s) its signed boot chain actually uses today, "
                 "extracted from the owner's own signed packages (shim vendor certificates) and checked against a second source."),
    },
    "semantics": {
        "spki_sha256": "Pin = SHA-256 of the DER SubjectPublicKeyInfo. Matching is by key, so a re-issued certificate for the same key matches "
                       "and a look-alike subject never does; tgos refuses to load a PEM whose SPKI differs from its pin.",
        "cert_sha256": "SHA-256 of the certificate DER as published by its owner (provenance; checked by tests and `wellknown_keys.py verify`).",
        "epic_listed": "true = counted as well-known by TGOS policy (SB-2, SB-3, K-1); false = recognised and named in reports but NOT counted.",
        "pending_epic_confirmation": "true = counted, but Epic has not confirmed this particular certificate (only Microsoft UEFI CA 2023).",
        "owner": "The Epic list owner entry the certificate is mapped to (null when not on Epic's list).",
        "roles": "shim-vendor = built into a distribution's Microsoft-signed shim (measured as MokListRT/vendor_db/Shim authority); "
                 "mok = enrolled into MokList by users or distribution tooling; db = UEFI signature database; kernel-signer/module-signer/option-rom as named.",
        "excluded": "Certificates examined and deliberately left out, with the reason (not counted, not recognised).",
    },
    "notes": [
        "All entries were obtained 2026-12-02 by evidence/keys/scripts/* inside the tgos-lab WSL distro; provenance per key is in "
        "evidence/keys/provenance.md and the raw logs in evidence/keys/logs/.",
        "Only certificates that can appear as authorities in PCR 7 (or as enrolled MOKs in PCR 14) are listed. Leaf signing certificates "
        "under a listed CA never appear there because shim measures the CA it matched, so they are not listed.",
        "This list is TGOS's best reconstruction, not Epic's list; a verifier result based on it is not an anti-cheat vendor decision.",
    ],
}


def main() -> None:
    check_only = "--check" in sys.argv
    keys, excluded = build_keys(), build_excluded()
    tmp = Path(tempfile.mkdtemp(prefix="wk-build-"))
    try:
        (tmp / "index.json").write_text(json.dumps(HEADER | {"excluded": excluded, "keys": []}, indent=2) + "\n")
        for k in keys:
            c = k.pop("cert")
            wkt.add_entry(tmp, c, retrieved=RETRIEVED, **k)
        idx = json.loads((tmp / "index.json").read_text())
        idx["excluded"] = excluded
        (tmp / "index.json").write_text(json.dumps(idx, indent=2) + "\n")
        problems = wkt.verify_index(tmp)
        if problems:
            raise BuildError("; ".join(problems))
        for e in idx["keys"]:
            print(f"{e['id']:40} {'pending' if e['pending_epic_confirmation'] else ('epic' if e['epic_listed'] else '-'):8} "
                  f"spki {e['spki_sha256']}  cert {e['cert_sha256']}")
        print(f"{len(idx['keys'])} keys, {len(excluded)} excluded entries; every primary/second source agreed")
        if check_only:
            same_files = all((OUT / p.name).exists() and (OUT / p.name).read_bytes() == p.read_bytes() for p in tmp.iterdir())
            print("index in repository is", "UP TO DATE" if same_files else "DIFFERENT from a rebuild")
            sys.exit(0 if same_files else 1)
        OUT.mkdir(parents=True, exist_ok=True)
        for old in OUT.glob("*.pem"):
            if not (tmp / old.name).exists():
                old.unlink()
                print(f"removed stale {old.name}")
        for p in tmp.iterdir():
            shutil.copyfile(p, OUT / p.name)
        print(f"wrote {OUT}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    try:
        main()
    except BuildError as e:
        sys.exit(f"BUILD FAILED: {e}")
