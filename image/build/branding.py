#!/usr/bin/python3
"""TGOS branding of /usr/lib/os-release, keeping Bazzite attribution (TGOS M4).

Rules:
  * NAME/ID/PRETTY_NAME/IMAGE_ID/IMAGE_VERSION/BUILD_ID identify TGOS; ID_LIKE says what it is built on.
  * VARIANT/VARIANT_ID, VERSION_ID, CPE_NAME, SUPPORT_END, LOGO, ANSI_COLOR stay as Bazzite ships them: TGOS
    does not change the desktop variant, the Fedora release or the package set's vulnerability identity.
  * Bazzite's support/bug URLs are NOT presented as TGOS's: they move to TGOS_BASE_* fields (attribution).
  * RELEASE_TYPE=development: this is an unreleased development build.
  * A developer build has the number of the version it leads up to (D-425). Its PRETTY_NAME, which is the line in the boot menu and in the
    desktop's "About this System", says that it is a pre-release of that version: the tested version has the same number.
Also writes /usr/share/tgos/image-info.json (base image digest and versions).
"""
import argparse
import json
import re
from pathlib import Path


def parse(text: str) -> list[tuple[str, str]]:
    out = []
    for line in text.splitlines():
        m = re.match(r"^([A-Z][A-Z0-9_]*)=(.*)$", line.strip())
        if not m:
            continue
        v = m.group(2)
        if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
            v = v[1:-1]
            v = re.sub(r"\\(.)", r"\1", v)
        out.append((m.group(1), v))
    return out


def quote(v: str) -> str:
    return '"' + re.sub(r'([\\"$`])', r"\\\1", v) + '"'


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--os-release", default="/usr/lib/os-release", type=Path)
    ap.add_argument("--tgos-version", required=True)
    ap.add_argument("--image-version", required=True)
    ap.add_argument("--base-image", required=True)
    ap.add_argument("--build-id", default="dev")
    ap.add_argument("--info-out", default="/usr/share/tgos/image-info.json", type=Path)
    a = ap.parse_args()

    base = dict(parse(a.os_release.read_text()))
    order = [k for k, _ in parse(a.os_release.read_text())]
    if base.get("ID") != "bazzite":
        raise SystemExit(f"branding: expected a Bazzite base (ID=bazzite), found ID={base.get('ID')}")
    bver = base.get("OSTREE_VERSION") or base.get("VERSION", "").split()[0]
    pre = f" {a.tgos_version} pre-release" if a.build_id.startswith("dev") else ""
    new = dict(base)
    new.update({
        "NAME": "TGOS",
        "PRETTY_NAME": f"TGOS{pre} (Bazzite-based)",
        "ID": "tgos",
        "ID_LIKE": "bazzite fedora",
        "VERSION": f"{a.image_version} (Bazzite {bver}, {base.get('VARIANT', 'Kinoite')})",
        "RELEASE_TYPE": "development",
        "DEFAULT_HOSTNAME": "tgos",
        "OSTREE_VERSION": a.image_version,
        "IMAGE_ID": "tgos",
        "IMAGE_VERSION": a.image_version,
        "BUILD_ID": f"TGOS {a.tgos_version} {a.build_id} on Bazzite {base.get('BUILD_ID', bver)}",
        "BOOTLOADER_NAME": f"TGOS {a.image_version}",
        "TGOS_VERSION": a.tgos_version,
        "TGOS_BASE_NAME": base.get("NAME", "Bazzite"),
        "TGOS_BASE_VERSION": bver,
        "TGOS_BASE_IMAGE": a.base_image,
        "TGOS_BASE_IMAGE_ID": base.get("IMAGE_ID", ""),
        "TGOS_BASE_HOME_URL": base.get("HOME_URL", ""),
        "TGOS_BASE_DOCUMENTATION_URL": base.get("DOCUMENTATION_URL", ""),
        "TGOS_BASE_SUPPORT_URL": base.get("SUPPORT_URL", ""),
        "TGOS_BASE_BUG_REPORT_URL": base.get("BUG_REPORT_URL", ""),
    })
    for k in ("HOME_URL", "DOCUMENTATION_URL", "SUPPORT_URL", "BUG_REPORT_URL"):
        new.pop(k, None)
    keys = [k for k in order if k in new] + [k for k in new if k not in order]
    body = "".join(f"{k}={quote(new[k])}\n" for k in keys)
    target = a.os_release.resolve()
    target.write_text(body)
    target.chmod(0o644)
    info = {"name": "TGOS", "tgos_version": a.tgos_version, "image_version": a.image_version, "build_id": a.build_id,
            "base_image": a.base_image, "base_name": base.get("NAME"), "base_version": bver,
            "base_variant": base.get("VARIANT"), "fedora_version": base.get("VERSION_ID")}
    a.info_out.parent.mkdir(parents=True, exist_ok=True)
    a.info_out.write_text(json.dumps(info, indent=2) + "\n")
    a.info_out.chmod(0o644)
    print(body)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
