# Terra: `hid-fanatecff` cannot be installed since the driver renamed its udev rules

**Status: notes, not filed; no text to paste.** For [terrapkg/packages](https://github.com/terrapkg/packages), the repository from which Universal Blue and Bazzite take the driver for Fanatec wheels. The maintainer decides whether and from
which account. [Terra's policy](https://docs.terrapkg.com/contributing/policies/) (read on 2026-12-22) lets nobody use an AI to write the text of an issue, a pull request or a comment: "All interactions must be your own words."
A change to a spec file may be found with an AI's help if the pull request says so (its template has a box) and the sender understands it. So below are facts for a person to use, not a text.

TGOS record: [KI-277](../known-issues.md), [E-500](../../evidence/M4/0.1.10/base/reviews.md).

**Look first** whether it is repaired: `dnf --repo=terra repoquery hid-fanatecff-kmod-common hid-fanatecff akmod-hid-fanatecff` must show the same version for all, and the spec file must no longer name `fanatec.rules`.

## The facts

- In terra45, on 2026-12-22, `akmod-hid-fanatecff` is at 0.3.0^20261209git.22b2112 and requires `hid-fanatecff-kmod-common` of at least that version. The newest common package there is 0.3.0^20261129git.60e2053.
- Between these two commits [the driver](https://github.com/gotzl/hid-fanatecff) renamed `fanatec.rules` to `71-fanatec.rules`.
- `anda/system/hid-fanatecff/kmod-common/hid-fanatecff.spec` still installs `fanatec.rules` as `99-fanatec.rules` and lists it under `%files`, in the branches `f45` and `frawhide`, also at 0.3.2 (426b20f). Both lines need the new name.
- The new rules use `TAG+="uaccess"`. That works only in a file whose name sorts before `73-seat-late.rules`, so installing the file under its old name `99-...` would not be enough.
- Universal Blue's build goes on when this package is missing, so Bazzite 45.20261221 (kernel 7.3.9) has no driver for these wheels.

## What was not shown

That the renamed file is what stops the build is inferred; the build logs were not read. The changed spec file was not built. The driver at 60e2053 and at 426b20f was compiled against the headers of kernel 7.3.9-ogc1.1; no wheel was tried.
